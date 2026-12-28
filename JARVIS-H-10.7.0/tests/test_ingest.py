from pathlib import Path
import pytest
from core.knowledge.ingest import _chunk, extract, IngestError


def test_chunking_respects_limits_and_overlap():
    text='a'*5000
    chunks=_chunk(text)
    assert all(len(part)<=1200 for part in chunks)
    assert len(chunks)>=5
    assert chunks[0][-200:]==chunks[1][:200]


def test_ingest_text_and_csv(tmp_path):
    txt=tmp_path/'manual.md'; txt.write_text('# Título\n\nContenido útil.',encoding='utf-8')
    output=list(extract(txt))
    assert len(output)==1 and 'Contenido útil' in output[0][0]
    csv=tmp_path/'data.csv'; csv.write_text('name,value\nalpha,1\nbeta,2',encoding='utf-8')
    assert 'alpha' in list(extract(csv))[0][0]


def test_ingest_rejects_unsupported_empty_and_symlink(tmp_path):
    bad=tmp_path/'bad.exe'; bad.write_text('x')
    with pytest.raises(IngestError): list(extract(bad))
    empty=tmp_path/'empty.txt'; empty.write_text('')
    with pytest.raises(IngestError): list(extract(empty))
    target=tmp_path/'target.txt'; target.write_text('secret')
    link=tmp_path/'link.txt'
    try: link.symlink_to(target)
    except (OSError, NotImplementedError): pytest.skip('symlinks no disponibles')
    with pytest.raises(IngestError): list(extract(link))
