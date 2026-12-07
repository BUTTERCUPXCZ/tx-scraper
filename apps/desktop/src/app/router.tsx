import { createHashHistory, createRootRoute, createRoute, createRouter, Link, Outlet, useMatchRoute } from "@tanstack/react-router";
import { DatabaseIcon, GaugeIcon, LibraryIcon, PackageIcon, RefreshCwIcon, ShieldCheckIcon } from "lucide-react";

import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar";
import { DataFolder } from "@/components/data-folder";
import { DashboardPage } from "@/pages/dashboard";
import { DatasetsPage } from "@/pages/datasets";
import { ExportsPage } from "@/pages/exports";
import { ScrapingPage } from "@/pages/scraping";
import { SourcesPage } from "@/pages/sources";
import { ValidationPage, ValidationReviewPage } from "@/pages/validation";

const NAV = [
  { to: "/", label: "Dashboard", icon: GaugeIcon, page: DashboardPage },
  { to: "/sources", label: "Sources", icon: LibraryIcon, page: SourcesPage },
  { to: "/scraping", label: "Scraping", icon: RefreshCwIcon, page: ScrapingPage },
  { to: "/datasets", label: "Datasets", icon: DatabaseIcon, page: DatasetsPage },
  { to: "/validation", label: "Validation", icon: ShieldCheckIcon, page: ValidationPage },
  { to: "/exports", label: "Exports", icon: PackageIcon, page: ExportsPage },
] as const;

function Shell() {
  const matchRoute = useMatchRoute();
  return (
    <SidebarProvider>
      <Sidebar>
        <SidebarHeader className="px-4 py-3 font-heading font-semibold">TX Dataset Scraper</SidebarHeader>
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupContent>
              <SidebarMenu>
                {NAV.map(({ to, label, icon: Icon }) => (
                  <SidebarMenuItem key={to}>
                    <SidebarMenuButton
                      isActive={Boolean(matchRoute({ to, fuzzy: to !== "/" }))}
                      render={<Link to={to} />}
                    >
                      <Icon aria-hidden />
                      <span>{label}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter>
          <DataFolder />
        </SidebarFooter>
      </Sidebar>
      <SidebarInset>
        <header className="flex h-12 items-center gap-2 border-b px-4">
          <SidebarTrigger />
        </header>
        <div className="p-6">
          <Outlet />
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}

const rootRoute = createRootRoute({ component: Shell });

const pages = NAV.map(({ to, page }) => createRoute({ getParentRoute: () => rootRoute, path: to, component: page }));

const reviewRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/validation/$documentId",
  component: function ReviewRoute() {
    const { documentId } = reviewRoute.useParams();
    return <ValidationReviewPage key={documentId} documentId={Number(documentId)} />;
  },
});

export function createAppRouter() {
  // Hash history: the packaged webview serves one index.html, so a reload must not ask for /sources from disk.
  return createRouter({ routeTree: rootRoute.addChildren([...pages, reviewRoute]), history: createHashHistory() });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
