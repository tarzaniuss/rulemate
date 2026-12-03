import { Alert, Loader } from '@mantine/core';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';

pdfjs.GlobalWorkerOptions.workerSrc = new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url).toString();

interface Props {
  file: string;
  page: number;
  scale: number;
  loadingLabel: string;
  errorText: string;
  onSize: (w: number, h: number) => void;
  onRendered: () => void;
}

/** Fallback only: client-side rendering of one page when the server page image is unavailable. */
export default function PdfPageFallback({ file, page, scale, loadingLabel, errorText, onSize, onRendered }: Props) {
  return (
    <Document
      key={file}
      file={file}
      loading={<Loader size="sm" aria-label={loadingLabel} />}
      error={
        <Alert color="red" data-testid="rules-load-error">
          {errorText}
        </Alert>
      }
    >
      <Page
        key={`${page}|${scale}`}
        pageNumber={page}
        scale={scale}
        renderAnnotationLayer={false}
        onLoadSuccess={(p) => p.originalWidth > 0 && onSize(p.originalWidth, p.originalHeight)}
        onRenderSuccess={onRendered}
      />
    </Document>
  );
}
