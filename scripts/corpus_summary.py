"""
Скрипт для аналізу реєстру документів і складання зведення.
Використання: python scripts/corpus_summary.py
"""

import sys
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ragrules.corpus.registry import load_registry  # noqa: E402

UNDEFINED = "не визначено"

registry_path = Path("data/registry.jsonl")

if not registry_path.exists():
    print(f"Error: {registry_path} not found", file=sys.stderr)
    sys.exit(1)

documents = [e.model_dump() for e in load_registry(registry_path)]

# Статистика
stats = {
    'total_docs': len(documents),
    'total_pages': 0,
    'by_group': defaultdict(lambda: {'count': 0, 'pages': 0, 'scans': 0, 'errors': []}),
    'by_kind': defaultdict(int),
    'by_language': defaultdict(int),
    'scans': [],
    'non_english': [],
    'errors': []
}

for doc in documents:
    # Базова інформація
    group = doc.get('group', 'unknown')
    kind = doc.get('kind') or UNDEFINED
    language = doc.get('language', 'unknown')
    pages = doc.get('pages', 0)
    is_scan = doc.get('is_scan', False)
    error = doc.get('error', None)
    doc_id = doc.get('id', 'unknown')
    
    # Накопичення статистики
    stats['total_pages'] += pages
    stats['by_group'][group]['count'] += 1
    stats['by_group'][group]['pages'] += pages
    if is_scan:
        stats['by_group'][group]['scans'] += 1
    stats['by_kind'][kind] += 1
    stats['by_language'][language] += 1
    
    # Помилки
    if error:
        stats['by_group'][group]['errors'].append(doc_id)
        stats['errors'].append({'doc_id': doc_id, 'error': error, 'group': group})
    
    # Скани
    if is_scan:
        stats['scans'].append({'doc_id': doc_id, 'group': group})
    
    # Не-англійські
    if language not in ['en', 'unknown']:
        stats['non_english'].append({'doc_id': doc_id, 'language': language, 'group': group})

# Вивід результатів
print("=" * 80)
print("CORPUS SUMMARY")
print("=" * 80)
print(f"\nTotal documents: {stats['total_docs']}")
print(f"Total pages: {stats['total_pages']}")
print(f"Scans: {len(stats['scans'])}")
print(f"Non-English: {len(stats['non_english'])}")
print(f"Errors: {len(stats['errors'])}")

print("\n" + "=" * 80)
print("BY GROUP")
print("=" * 80)
for group, data in sorted(stats['by_group'].items()):
    print(f"\n{group}:")
    print(f"  Documents: {data['count']}")
    print(f"  Pages: {data['pages']}")
    print(f"  Scans: {data['scans']}")
    print(f"  Errors: {len(data['errors'])} {data['errors']}")

print("\n" + "=" * 80)
print("BY KIND")
print("=" * 80)
for kind, count in sorted(stats['by_kind'].items(), key=lambda x: (-x[1], x[0])):
    print(f"{kind}: {count}")

print("\n" + "=" * 80)
print("BY LANGUAGE")
print("=" * 80)
for lang, count in sorted(stats['by_language'].items(), key=lambda x: -x[1]):
    print(f"{lang}: {count}")

if stats['non_english']:
    print("\n" + "=" * 80)
    print("NON-ENGLISH DOCUMENTS")
    print("=" * 80)
    for item in stats['non_english']:
        print(f"  {item['doc_id']}: {item['language']} (group: {item['group']})")

if stats['scans']:
    print("\n" + "=" * 80)
    print("SCANNED DOCUMENTS")
    print("=" * 80)
    for item in stats['scans']:
        print(f"  {item['doc_id']} (group: {item['group']})")

if stats['errors']:
    print("\n" + "=" * 80)
    print("DOCUMENTS WITH ERRORS")
    print("=" * 80)
    for item in stats['errors']:
        print(f"  {item['doc_id']}: {item['error']} (group: {item['group']})")

print("\n" + "=" * 80)
print("TABLE: Documents by Group")
print("=" * 80)
print(f"{'ID':<5} | {'Group':<15} | {'Kind':<20} | {'Language':<10} | {'Pages':<6} | {'Scan':<5} | {'Error':<20}")
print("-" * 100)
for i, doc in enumerate(sorted(documents, key=lambda x: (x.get('group', ''), x.get('id', ''))), 1):
    doc_id = doc.get('id', '')[:20]
    group = doc.get('group', '')[:15]
    kind = (doc.get('kind') or UNDEFINED)[:20]
    language = doc.get('language', '')[:10]
    pages = str(doc.get('pages', 0))[:6]
    is_scan = str(doc.get('is_scan', False))[:5]
    error = (doc.get('error', '') or 'OK')[:20]
    print(f"{i:<5} | {group:<15} | {kind:<20} | {language:<10} | {pages:<6} | {is_scan:<5} | {error:<20}")

