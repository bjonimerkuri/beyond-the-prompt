import { notFound } from "next/navigation";
import { sections } from "@/lib/navigation";
import { Workspace } from "@/components/workspace";
export default async function Page({ params }: { params: Promise<{section: string}> }) {
  const { section } = await params;
  if (!sections.some((entry) => entry.id === section)) notFound();
  return <Workspace section={section} />;
}
