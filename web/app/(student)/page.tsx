// Placeholder home until sign-in arrives (Phase 1 step 4). The student area lives at /, the staff area at /staff.
export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-12 sm:px-6">
      <p className="text-sm font-semibold tracking-wide text-accent-500 uppercase">KIET Deemed to be University</p>
      <h1 className="mt-2 text-2xl font-semibold text-navy-900">KIET Projects</h1>
      <p className="mt-4 text-base text-ink">Your Major and Mini Project team, deadlines, marks and remarks, in one place.</p>
      <div className="mt-8 rounded-card bg-white p-4 ring-1 ring-line">
        <p className="text-base text-ink">The portal is being set up. You will be able to sign in with your KIET Google account soon.</p>
        <p className="mt-2 text-sm text-muted">Questions? Contact your project coordinator.</p>
      </div>
    </main>
  );
}
