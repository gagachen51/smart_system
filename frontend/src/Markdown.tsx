import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

const components = {
  a: (props: any) => <a {...props} target="_blank" rel="noreferrer" />,
  table: (props: any) => (
    <div className="md-table-wrap">
      <table {...props} />
    </div>
  ),
  code: (props: any) => {
    const { inline, className, children, ...rest } = props;
    return (
      <code className={className || ''} {...rest}>
        {children}
      </code>
    );
  },
} as any;

export default function Markdown({ content }: { content: string }) {
  return (
    <div className="markdown-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content || ''}
      </ReactMarkdown>
    </div>
  );
}
