// What the Settings rows say, kept apart from the screen so it can be tested.
/** The two counts of the Studio group: class types on offer (archived ones are not) and weekly classes. */
export const studioCounts = (types: { archived_at: string | null }[], series: unknown[]) => ({
  types: types.filter((c) => c.archived_at === null).length,
  weekly: series.length,
});
