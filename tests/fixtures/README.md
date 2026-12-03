# Test fixtures

There are no data files here on purpose.

The sample package supplied for the hackathon may not be shared, published or used for
any other purpose, so none of it (and no excerpt of it) belongs in this repository.

Tests build their inputs in code: `tests/helpers.py` draws synthetic schedule PDFs with PyMuPDF
and writes synthetic workbooks with xlsxwriter. The values are invented; the *shapes* (merged
header cells, tables continuing across pages, hidden sheets, cached error values) are modelled
on what the sample package looks like.
