"""Fixture-only oracle. Expected guards are hand labeled independently of the parser."""
import json
from edgedb.demo import FIXTURE

class Memory:
    def __init__(self):
        doc = json.loads(FIXTURE.read_text(encoding='utf8'))
        self.links = [(f'link-{i}', row[0], row[1], row[3])
                      for i, row in enumerate(doc['links']) if len(row) == 5]
        self.nodes = {item for row in self.links for item in row[1:3]}

    @staticmethod
    def condition(index, scenario):
        if index in ('link-0','link-2','link-3'):
            return {'smg':'true', 'civilian':'false'}.get(scenario,'unknown')
        if index == 'link-4':
            return {'sport':'true', 'base':'false'}.get(scenario,'unknown')
        if index == 'link-5':
            return {'sport':'false','base':'true','sport-incomplete':'false'}.get(scenario,'unknown')
        return 'true'

    def neighbors(self, key, reverse, scenario):
        return [(i, source, target, location, self.condition(i, scenario))
                for i, source, target, location in self.links if (target if reverse else source) == key]

    def paths(self, start, end, scenario, applicable=False, depth=5):
        def visit(node, seen, steps):
            if len(steps) >= depth:
                return
            for i, _, target, location, state in self.neighbors(node, False, scenario):
                if target in seen or (applicable and state == 'false'):
                    continue
                new = steps + ((i, location, state),)
                if target == end:
                    yield new
                else:
                    yield from visit(target, seen | {target}, new)
        return sorted(visit(start, {start}, ()))
