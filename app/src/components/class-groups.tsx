import { GroupPills } from "@/components/group-pills";
import { groupLabels } from "@/schedule/groups";
import { useClassTypes } from "@/schedule/use-class-types";
import { useGroups } from "@/schedule/use-groups";

// The groups of a class's type, for the class page. If either list does not load, nothing shows.
export function ClassGroups({ classTypeId }: { classTypeId: string }) {
  const types = useClassTypes();
  const groups = useGroups();
  if (types.status !== "ready" || groups.status !== "ready") return null;
  const ids = types.types.find((c) => c.id === classTypeId)?.group_ids ?? [];
  return <GroupPills names={groupLabels(groups.groups, ids)} />;
}
