import os
import tempfile

from cjson_mast.graph.nodes.valgrind import parse_valgrind_xml


def test_parse_clean_valgrind():
    xml = '<?xml version="1.0"?><valgrindoutput></valgrindoutput>'
    with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as f:
        f.write(xml)
        path = f.name

    result = parse_valgrind_xml(path)
    os.unlink(path)

    assert result["ok"] is True
    assert result["definitely_lost"] == 0
    assert result["invalid_reads"] == 0
    assert result["invalid_writes"] == 0


def test_parse_invalid_read():
    xml = '<?xml version="1.0"?><valgrindoutput><error><kind>InvalidRead</kind></error></valgrindoutput>'
    with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as f:
        f.write(xml)
        path = f.name

    result = parse_valgrind_xml(path)
    os.unlink(path)

    assert result["ok"] is False
    assert result["invalid_reads"] == 1
    assert result["definitely_lost"] == 0


def test_parse_definitely_lost():
    xml = '<?xml version="1.0"?><valgrindoutput><error><kind>DefinitelyLost</kind><xwhat><leakedbytes>16</leakedbytes></xwhat></error></valgrindoutput>'
    with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as f:
        f.write(xml)
        path = f.name

    result = parse_valgrind_xml(path)
    os.unlink(path)

    assert result["ok"] is False
    assert result["definitely_lost"] == 16
    assert len(result["errors"]) == 1
