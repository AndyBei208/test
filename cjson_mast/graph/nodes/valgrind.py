import xml.etree.ElementTree as ET


def parse_valgrind_xml(xml_path: str) -> dict:
    """解析 Valgrind XML 输出"""
    tree = ET.parse(xml_path)
    root = tree.getroot()

    result = {
        "definitely_lost": 0,
        "indirectly_lost": 0,
        "possibly_lost": 0,
        "invalid_reads": 0,
        "invalid_writes": 0,
        "errors": [],
        "ok": True
    }

    for error in root.findall("./error"):
        kind = error.find("kind")
        if kind is None:
            continue

        kind_text = kind.text

        if "Lost" in kind_text:
            leaked = error.find("xwhat/leakedbytes")
            bytes_val = int(leaked.text) if leaked is not None else 0
            if "DefinitelyLost" in kind_text:
                result["definitely_lost"] += bytes_val
            elif "IndirectlyLost" in kind_text:
                result["indirectly_lost"] += bytes_val
            elif "PossiblyLost" in kind_text:
                result["possibly_lost"] += bytes_val
        elif "InvalidRead" in kind_text:
            result["invalid_reads"] += 1
        elif "InvalidWrite" in kind_text:
            result["invalid_writes"] += 1

        result["errors"].append({
            "kind": kind_text,
            "summary": error.find("xwhat/text").text if error.find("xwhat/text") is not None else ""
        })

    result["ok"] = (
        result["definitely_lost"] == 0 and
        result["invalid_reads"] == 0 and
        result["invalid_writes"] == 0
    )

    return result
