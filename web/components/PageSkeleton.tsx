/** While a page loads: the shape of the page, never a blank screen (ui-ux §6). */
export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="mx-auto max-w-3xl animate-pulse px-4 py-6 sm:px-6">
      <div className="h-14 rounded-card bg-white ring-1 ring-line" />
      <div className="mt-6 h-6 w-48 rounded-full bg-line" />
      <div className="mt-3 h-4 w-72 rounded-full bg-line" />
      <div className="mt-6 h-28 rounded-card bg-white ring-1 ring-line" />
      <div className="mt-4 h-28 rounded-card bg-white ring-1 ring-line" />
    </div>
  );
}
