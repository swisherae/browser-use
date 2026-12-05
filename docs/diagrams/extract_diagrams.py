"""Write every Mermaid diagram in docs/SAD.md to docs/diagrams/NAME.mmd.

docs/SAD.md is the master copy. Each diagram there is a ```mermaid block preceded by a
<!-- diagram: NAME --> marker. Run from anywhere:

	python docs/diagrams/extract_diagrams.py

Render with: npx -p @mermaid-js/mermaid-cli mmdc -i docs/diagrams/NAME.mmd -o docs/diagrams/NAME.svg
"""

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAD = HERE.parent / 'SAD.md'
BLOCK = re.compile(r'<!-- diagram: (?P<name>[\w-]+) -->\s*```mermaid\n(?P<source>.*?)```', re.DOTALL)


def main() -> None:
	text = SAD.read_text(encoding='utf-8')
	names = []
	for match in BLOCK.finditer(text):
		name = match['name']
		assert name not in names, f'duplicate diagram name: {name}'
		names.append(name)
		(HERE / f'{name}.mmd').write_text(match['source'], encoding='utf-8')
	blocks = text.count('```mermaid')
	assert blocks == len(names), f'{blocks} mermaid blocks but only {len(names)} have a diagram marker'
	print(f'Wrote {len(names)} diagrams to {HERE}')


if __name__ == '__main__':
	main()
