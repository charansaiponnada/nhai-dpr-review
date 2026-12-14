# Test fixtures

There are no data files here on purpose.

Real DPR packages are confidential, so none of one (and no excerpt of one) belongs in this
repository.

Tests build their inputs in code: `tests/helpers.py` draws synthetic schedule PDFs with PyMuPDF
and writes synthetic workbooks with xlsxwriter. The values are invented; the *shapes* (merged
header cells, tables continuing across pages, hidden sheets, cached error values) are modelled
on what real packages look like.
