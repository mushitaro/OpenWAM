"""Builds view/index.html (the VANOS map page) from page.html and a proposal.json.  usage: page_build.py <proposal.json>"""
import sys
page = open('page.html', encoding='utf-8').read(); data = open(sys.argv[1], encoding='utf-8').read()
assert '</' not in data and page.count('__DATA__') == 1
open('index.html', 'w', encoding='utf-8', newline='\n').write(page.replace('__DATA__', data))
