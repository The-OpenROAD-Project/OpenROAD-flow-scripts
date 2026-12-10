#!/usr/bin/env python3
import sys
import xml.etree.ElementTree as ET


def main(argv: list[str]) -> int:
    report_file = argv[0]
    count = 0
    parents = []
    for event, element in ET.iterparse(report_file, events=("start", "end")):
        if event == "start":
            parents.append(element)
            continue
        if element.tag == "item":
            count += 1
        element.clear()
        parents.pop()
        if parents:
            parents[-1].remove(element)
    print(count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
