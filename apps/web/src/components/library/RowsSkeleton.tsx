interface RowsSkeletonProps {
  /** What is loading, read to screen readers (the rows themselves are decoration). */
  label: string;
}

/**
 * Five placeholder rows the size of real library rows, so the panel holds its height while a list
 * loads and nothing below it jumps when the rows arrive (w4-ux P1-6: the phone For you tab had a
 * one-line note, then the sidebar dropped a screen when the picks came in).
 */
export function RowsSkeleton({ label }: RowsSkeletonProps) {
  return (
    <>
      <p className="visually-hidden" role="status">
        {label}
      </p>
      <ul className="rows" aria-busy="true" aria-hidden="true">
        {Array.from({ length: 5 }, (_, i) => (
          <li key={i}>
            <div className="row row--skeleton">
              <div className="row__body">
                <div className="skeleton" style={{ width: 140, height: 16 }} />
                <div className="skeleton sk-card-title" />
                <div className="skeleton sk-line" style={{ width: "80%" }} />
              </div>
              <div className="skeleton row__thumb" />
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
