import { readFileSync } from "node:fs";
import path from "node:path";
import RouteDetail from "./RouteDetail";

// One static page per basket route, from the published snapshot's route list.
export const dynamicParams = false;

export function generateStaticParams() {
  const file = path.join(process.cwd(), "public", "snapshot", "routes.json");
  return JSON.parse(readFileSync(file, "utf8")).map((r) => ({ route: r.route }));
}

export default async function RoutePage({ params }) {
  const { route } = await params;
  return <RouteDetail route={route} />;
}
