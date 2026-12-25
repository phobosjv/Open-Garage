import type { DocumentResponse } from '../../lib/api-types'
import { useFoundIn } from '../../lib/search-memory'
import { PageBar } from './PageBar'
import { SearchInside } from './SearchInside'
import { usePdf } from './use-pdf'
import { useViewerState } from './use-viewed-page'
import { Progress, ViewerFrame } from './ViewerFrame'
import styles from './viewer.module.css'

/** Un PDF, o la versión en PDF de un Word o un Excel. */
export function PdfScreen({ document }: { document: DocumentResponse }) {
  const { searchId } = useViewerState()
  const { text, words } = useFoundIn(searchId, document.id)
  const { box, view, bytes, lost, retry, goTo } = usePdf(document, words)
  const { pdf, page, isDrawn, chapters, failure, tip } = view
  return (
    <ViewerFrame
      document={document}
      page={page}
      chapters={chapters}
      onChapter={(chapter) => pdf?.goToChapter(chapter)}
      search={
        <SearchInside document={document} firstText={text} disabled={pdf === null} onGo={goTo} />
      }
      footer={<PageBar target={pdf} page={page} pages={pdf?.pages ?? null} onGo={goTo} />}
    >
      <div
        ref={box}
        className={`${styles.box} ${styles.pages}`}
        role="region"
        aria-label="Páginas"
        tabIndex={0}
      >
        {/* Lo que hay dentro lo pone y lo quita pdf.js. */}
        <div className="pdfViewer" />
      </div>
      <p role="status" className={styles.tip}>
        {tip}
      </p>
      <Progress
        document={document}
        isDrawn={isDrawn}
        bytes={bytes}
        failure={failure}
        lost={lost}
        onRetry={retry}
      />
    </ViewerFrame>
  )
}
