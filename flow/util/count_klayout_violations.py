#!/usr/bin/env python3
import sys
import xml.etree.ElementTree as ET


def main(argv: list[str]) -> int:
    report_file = argv[0]
    count = 0
    for _, element in ET.iterparse(report_file):
        if element.tag == "item":
            count += 1
        element.clear()
    print(count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
