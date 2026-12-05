/** Split a hash into fixed-size groups. Presentation only (same as Jinja's hash_groups). */
export function hashGroups(value: string, size = 8): string[] {
  const groups: string[] = [];
  for (let index = 0; index < value.length; index += size) groups.push(value.slice(index, index + size));
  return groups;
}

export interface HashGroupsProps {
  value: string;
  /** Accessible name, e.g. "Stored verdict hash". */
  label: string;
  /**
   * Another hash to compare with. Matching groups are marked "same"; differing
   * groups are marked "differs" in text, underlined and coloured.
   */
  compareTo?: string;
  size?: number;
}

export function HashGroups({ value, label, compareTo, size = 8 }: HashGroupsProps) {
  const other = compareTo === undefined ? null : hashGroups(compareTo, size);
  return <div className="hash" role="group" aria-label={label} title={value}>
    {hashGroups(value, size).map((group, index) => {
      if (other === null) return <span key={index}>{group}</span>;
      const same = other[index] === group;
      return <span key={index} className={same ? "same" : "diff"}>{group}{!same && <span className="sr-only"> (differs)</span>}</span>;
    })}
  </div>;
}
