"""README links to a line of code must keep pointing at the code they name."""
import re

from src import config


def test_line_links_point_to_the_named_code():
    links = re.findall(r'\[`([^`]+)`\]\(([\w./-]+)#L(\d+)\)', (config.ROOT / 'README.md').read_text(encoding='utf-8'))
    assert links
    wrong = [f'{path}#L{line} does not contain {name}' for name, path, line in links
             if name not in (config.ROOT / path).read_text(encoding='utf-8').splitlines()[int(line) - 1]]
    assert not wrong
