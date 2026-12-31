import { SkeletonRows } from "@/components/ui/skeleton";
export default function Loading() {
  return (
    <div className="p-6">
      <SkeletonRows rows={5} />
    </div>
  );
}
