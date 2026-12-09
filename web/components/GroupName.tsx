import { groupName, groupNumber } from "@/lib/format";

/** A team as the department names it: "Group 7" in bold, with the portal's code small beside it. */
export function GroupName({ code, className = "" }: { code: string; className?: string }) {
  if (groupNumber(code) === null) return <span className={`font-semibold text-navy-900 ${className}`}>{code}</span>;
  return (
    <span className={className}>
      <span className="font-bold text-navy-900">{groupName(code)}</span> <span className="text-xs font-normal text-muted">{code}</span>
    </span>
  );
}
