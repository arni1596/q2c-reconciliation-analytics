# Evidence report

This folder is a static Evidence project. Pages use Markdown, DuckDB SQL, and components such as `<BigValue>`, `<BarChart>`, and `<DataTable>`.

The current `evidence-dev/template` is Evidence Studio. Studio validates Markdoc with `evidence validate`, and it does not query a local DuckDB file or emit a static site. This report stays on the last static Evidence template so the synthetic quote-to-cash extracts in `sources/q2c/` can be queried locally and built for static hosting.

- Label every page as synthetic enterprise data.
- Query `q2c.exceptions` and `q2c.reconciliation`. Do not invent source fields.
- Refresh sources with `npm run sources`, then `npm run build`.
- Check page SQL with `npm run validate` from this folder.
