import type { DocumentResponse } from '../../lib/api-types'
import { PageBar } from './PageBar'
import { usePdf } from './use-pdf'
import { Progress, ViewerFrame } from './ViewerFrame'
import styles from './viewer.module.css'

/** Un PDF, o la versión en PDF de un Word o un Excel. */
export function PdfScreen({ document }: { document: DocumentResponse }) {
  const { box, view, bytes, lost, retry, goTo } = usePdf(document)
  const { pdf, page, isDrawn, chapters, failure, tip } = view
  return (
    <ViewerFrame
      document={document}
      page={page}
      chapters={chapters}
      onChapter={(chapter) => pdf?.goToChapter(chapter)}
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
