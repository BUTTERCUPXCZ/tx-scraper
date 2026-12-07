//! Starts the local FastAPI backend as a child process (docs/02, docs/11): a fresh random token and a free
//! loopback port per launch, passed through the environment only. Readiness is checked by the UI polling
//! /api/v1/health; shutdown sends SIGTERM so the backend can cancel its running job, then kills after a grace period.
use std::io;
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Serialize;

/// The backend waits up to 10 s for its running job; this leaves room for that plus process exit.
const SHUTDOWN_GRACE: Duration = Duration::from_secs(15);

#[derive(Clone, Serialize)]
pub struct Connection {
    pub base_url: String,
    pub token: String,
    /// Shown in the UI so demo or test folders are never mistaken for the user's own data.
    pub data_dir: String,
    pub data_dir_is_default: bool,
}

#[derive(Serialize)]
pub struct Status {
    pub connection: Option<Connection>,
    /// Set when the backend could not be started or has exited; the UI shows it on the startup screen.
    pub error: Option<String>,
}

pub struct Backend {
    connection: Connection,
    child: Mutex<Option<Child>>,
    start_error: Option<String>,
}

impl Backend {
    pub fn start(data_dir: &Path, data_dir_is_default: bool) -> Self {
        let token = new_token();
        let (child, port, start_error) = match spawn(data_dir, &token) {
            Ok((child, port)) => (Some(child), port, None),
            Err(error) => (None, 0, Some(format!("could not start the backend: {error}"))),
        };
        Backend {
            connection: Connection {
                base_url: format!("http://127.0.0.1:{port}"),
                token,
                data_dir: data_dir.display().to_string(),
                data_dir_is_default,
            },
            child: Mutex::new(child),
            start_error,
        }
    }

    pub fn status(&self) -> Status {
        if let Some(error) = &self.start_error {
            return Status { connection: None, error: Some(error.clone()) };
        }
        let mut guard = self.child.lock().unwrap();
        let exited = match guard.as_mut().map(Child::try_wait) {
            Some(Ok(Some(code))) => Some(format!("the backend exited ({code}); see the terminal or log for why")),
            Some(Err(error)) => Some(format!("could not check the backend: {error}")),
            _ => None,
        };
        match exited {
            Some(error) => Status { connection: None, error: Some(error) },
            None => Status { connection: Some(self.connection.clone()), error: None },
        }
    }

    pub fn stop(&self) {
        let Some(mut child) = self.child.lock().unwrap().take() else { return };
        terminate(&child);
        let deadline = Instant::now() + SHUTDOWN_GRACE;
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        // Past the grace period: next startup's recovery marks the job interrupted (docs/08).
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn spawn(data_dir: &Path, token: &str) -> io::Result<(Child, u16)> {
    std::fs::create_dir_all(data_dir)?;
    // shortcut: the port is released before uvicorn binds it, so another process could take it in between; the
    // backend then fails to start and the startup screen says so. Upgrade: pass a listening socket if it matters.
    let port = TcpListener::bind("127.0.0.1:0")?.local_addr()?.port();
    let backend_dir = backend_dir();
    // Development only (M5): `uv run` in the repository's backend. The packaged sidecar is Milestone 7 (docs/15).
    let mut command = Command::new("uv");
    command
        .args(["run", "--frozen", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", &port.to_string()])
        .current_dir(&backend_dir)
        .env("TXDS_DATA_DIR", data_dir)
        .env("TXDS_API_TOKEN", token);
    stop_with_parent(&mut command);
    Ok((command.spawn()?, port))
}

/// If the shell dies without its exit handler (crash, kill), the backend gets SIGTERM instead of living on with the
/// runner lock, which would make the next launch fail with runner_busy.
#[cfg(target_os = "linux")]
fn stop_with_parent(command: &mut Command) {
    use std::os::unix::process::CommandExt;
    unsafe {
        command.pre_exec(|| {
            if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM) == 0 { Ok(()) } else { Err(io::Error::last_os_error()) }
        });
    }
}

#[cfg(not(target_os = "linux"))]
fn stop_with_parent(_command: &mut Command) {
    // shortcut: macOS/Windows have no parent-death signal; an orphaned backend must be stopped by hand. Upgrade with a
    // job object (Windows) or a watchdog pipe when those platforms are packaged (M7).
}



fn backend_dir() -> PathBuf {
    std::env::var_os("TXDS_BACKEND_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).join("../../backend"))
}

fn new_token() -> String {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).expect("the operating system's random source is unavailable");
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(unix)]
fn terminate(child: &Child) {
    // `uv run` forwards SIGTERM to uvicorn, which runs the app's shutdown (cancel the job, release the lock).
    unsafe { libc::kill(child.id() as libc::pid_t, libc::SIGTERM) };
}

#[cfg(not(unix))]
fn terminate(_child: &Child) {
    // shortcut: no graceful signal on Windows; stop() kills after the grace period and recovery handles the job.
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_long_hex_and_differ() {
        let (a, b) = (new_token(), new_token());
        assert_eq!(a.len(), 64);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }

    #[cfg(unix)]
    #[test]
    fn stop_terminates_gracefully_and_status_then_reports_no_child() {
        // Stands in for uv/uvicorn: exits 0 on SIGTERM, as the backend does after its shutdown.
        let child = Command::new("sh").args(["-c", "trap 'exit 0' TERM; sleep 30 & wait"]).spawn().unwrap();
        let backend = Backend {
            connection: Connection {
                base_url: "http://127.0.0.1:1".into(),
                token: new_token(),
                data_dir: "/tmp".into(),
                data_dir_is_default: false,
            },
            child: Mutex::new(Some(child)),
            start_error: None,
        };
        std::thread::sleep(Duration::from_millis(200)); // let the shell install its trap
        assert!(backend.status().error.is_none());
        let started = Instant::now();
        backend.stop();
        assert!(started.elapsed() < Duration::from_secs(5), "SIGTERM should end it well before the kill deadline");
        assert!(backend.child.lock().unwrap().is_none());
        backend.stop(); // idempotent: the exit handler may run after a failed start or twice
    }

    #[test]
    fn a_failed_start_reports_an_error_and_no_connection() {
        let file = std::env::temp_dir().join(format!("txds-not-a-dir-{}", new_token()));
        std::fs::write(&file, b"").unwrap();
        let backend = Backend::start(&file, false); // create_dir_all fails: the data dir is a file
        let status = backend.status();
        assert!(status.connection.is_none());
        assert!(status.error.unwrap().starts_with("could not start the backend"));
        std::fs::remove_file(file).unwrap();
    }
}
