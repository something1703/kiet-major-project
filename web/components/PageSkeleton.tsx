/** While a page loads: the shape of the page, never a blank screen (ui-ux §6). After InnoTech26's portal skeleton. */
export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="mx-auto max-w-4xl animate-pulse space-y-6 px-4 py-12 sm:px-6">
      <div className="h-4 w-40 rounded-full bg-line" />
      <div className="h-10 w-72 max-w-full rounded-full bg-line" />
      <div className="h-40 rounded-3xl bg-white ring-1 ring-line" />
      <div className="h-64 rounded-3xl bg-white ring-1 ring-line" />
    </div>
  );
}
