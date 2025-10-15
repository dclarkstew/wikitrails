import os
import shutil
import sqlite3
import csv
import re
import datetime
from urllib.parse import urlsplit, urlunsplit, unquote, quote

# -------------------------------
# Paths and setup
# -------------------------------
def get_chrome_history_path():
    user = os.getenv('USERPROFILE')
    return os.path.join(user, r'AppData\Local\Google\Chrome\User Data\Default\History')

def copy_history_db(src_path):
    temp_path = os.path.join(os.getenv('TEMP'), 'History_copy')
    shutil.copy2(src_path, temp_path)
    return temp_path

# -------------------------------
# Data extraction
# -------------------------------
def extract_wikipedia_urls_with_time(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, last_visit_time
        FROM urls
        WHERE url LIKE 'https://en.wikipedia.org/wiki/%'
    """)
    results = []
    for url, chrome_time in cursor.fetchall():
        # Chrome time = microseconds since Jan 1, 1601 (UTC)
        visit_time = datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=chrome_time)
        results.append((url, visit_time))
    conn.close()
    return results

# -------------------------------
# URL/title helper
# -------------------------------
def extract_title_from_url(url):
    """Return a human-friendly article title (decoded, underscores -> spaces) from a Wikipedia URL."""
    try:
        parts = urlsplit(url)
        path = unquote(parts.path or '')
        if path.startswith('/wiki/'):
            title = path.split('/wiki/', 1)[1]
        else:
            title = path.lstrip('/')
        # replace underscores with spaces and common typographic dashes
        title = title.replace('_', ' ')
        replacements = {
            '\u2013': '-', '\u2014': '-', '\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u00a0': ' '
        }
        for k, v in replacements.items():
            title = title.replace(k, v)
        return title
    except Exception:
        return url

# -------------------------------
# Filtering and formatting
# -------------------------------
def filter_article_urls(urls_with_time):
    """
    Aggregate visits per article URL.
    Returns dict[url] = {'first': datetime, 'last': datetime, 'count': int}
    """
    aggregated = {}
    pattern = re.compile(r'^https://en\.wikipedia\.org/wiki/([^:#]+)$')
    exclude_prefixes = ("Main_Page", "Special:", "Talk:", "User:", "File:",
                        "Category:", "Help:", "Portal:", "Template:", "Draft:")

    for url, visit_time in urls_with_time:
        match = pattern.match(url)
        if not match:
            continue
        title = match.group(1)
        if any(title.startswith(prefix) for prefix in exclude_prefixes):
            continue
        if url not in aggregated:
            aggregated[url] = {'first': visit_time, 'last': visit_time, 'count': 1}
        else:
            entry = aggregated[url]
            if visit_time < entry['first']:
                entry['first'] = visit_time
            if visit_time > entry['last']:
                entry['last'] = visit_time
            entry['count'] += 1
    return aggregated

# -------------------------------
# Stats and output
# -------------------------------
def calc_percent_of_total(num_articles, total_articles=6_800_000):
    return round((num_articles / total_articles) * 100, 8)


def read_csv_to_dict(output_file):
    """
    Read an existing CSV into a dict: url -> (first_datetime, last_datetime, count).
    Accepts legacy formats:
      - url, last
      - url, first, last
      - url, first, last, count
    """
    data = {}
    try:
        with open(output_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            headers = next(reader, None)
            for row in reader:
                if len(row) < 2:
                    continue
                url = row[0]
                # Determine columns
                if len(row) == 2:
                    ts_first = row[1]
                    ts_last = row[1]
                    count = 1
                elif len(row) == 3:
                    ts_first = row[1]
                    ts_last = row[2]
                    count = 1
                else:
                    ts_first = row[1]
                    ts_last = row[2]
                    try:
                        count = int(row[3])
                    except Exception:
                        count = 1
                # parse timestamps with best-effort
                def _parse(ts):
                    try:
                        return datetime.datetime.fromisoformat(ts)
                    except Exception:
                        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                            try:
                                return datetime.datetime.strptime(ts, fmt)
                            except Exception:
                                continue
                    return None
                dt_first = _parse(ts_first)
                dt_last = _parse(ts_last)
                if dt_first is None or dt_last is None:
                    continue
                data[url] = (dt_first, dt_last, count)
    except FileNotFoundError:
        pass
    return data


def merge_url_dicts(old_dict, new_dict):
    """
    Merge two mappings:
    old_dict: url -> (first_dt, last_dt, count)
    new_dict: url -> {'first','last','count'} OR url -> last_dt (not used now)
    Returns merged mapping url -> (first_dt, last_dt, count)
    """
    merged = old_dict.copy()
    for url, new in new_dict.items():
        # new may be a dict with keys or a datetime; handle dict form expected from filter_article_urls
        if isinstance(new, dict):
            new_first = new['first']
            new_last = new['last']
            new_count = new.get('count', 1)
        else:
            # fallback: treat new as a single last datetime
            new_first = new_last = new
            new_count = 1

        if url not in merged:
            merged[url] = (new_first, new_last, new_count)
        else:
            old_first, old_last, old_count = merged[url]
            merged_first = old_first if old_first <= new_first else new_first
            merged_last = old_last if old_last >= new_last else new_last
            merged_count = old_count + new_count
            merged[url] = (merged_first, merged_last, merged_count)
    return merged


def save_to_csv(url_dict, output_file='wikipedia_history.csv'):
    """
    Writes/merges data into CSV with columns:
      URL, First Visit (UTC), Last Visit (UTC), Count

    url_dict expected format: url -> {'first':dt, 'last':dt, 'count':int}
    Prints added URLs (normalized) and recently revisited articles with previous->new last times.
    """
    # load existing data (url -> (first_dt, last_dt, count))
    if os.path.exists(output_file):
        existing = read_csv_to_dict(output_file)
    else:
        existing = {}

    merged = existing.copy()
    added = []
    recently_revisited = []  # tuples (url, prev_last, new_last, added_count_delta)

    for url, new_entry in url_dict.items():
        new_first = new_entry['first']
        new_last = new_entry['last']
        new_count = new_entry.get('count', 1)

        if url not in existing:
            merged[url] = (new_first, new_last, new_count)
            added.append(url)
        else:
            old_first, old_last, old_count = existing[url]
            # if new visit is later than recorded last, it's a revisit
            if new_last > old_last:
                merged_first = old_first if old_first <= new_first else new_first
                merged_last = new_last
                merged_count = old_count + new_count
                merged[url] = (merged_first, merged_last, merged_count)
                recently_revisited.append((url, old_last, new_last, new_count))
            else:
                # update first if this visit is earlier than recorded first and increment count
                merged_first = old_first if old_first <= new_first else new_first
                merged_last = old_last
                merged_count = old_count + new_count
                merged[url] = (merged_first, merged_last, merged_count)

    # overwrite CSV with merged results (URL, First Visit, Last Visit, Count)
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Wikipedia Article URL', 'First Visit (UTC)', 'Last Visit (UTC)', 'Count'])
        for url, (first_dt, last_dt, count) in sorted(merged.items(), key=lambda x: x[1][1], reverse=True):
            writer.writerow([url, first_dt.isoformat(), last_dt.isoformat(), str(count)])

    # Print summary
    print(f"Updated file {output_file}: merged total {len(merged)} rows.")
    if added:
        print(f"Added {len(added)} new articles:")
        for u in added:
            print(f"  + {extract_title_from_url(u)}")

    if recently_revisited:
        # Build table rows using merged data (so we show final counts and first/last)
        rows = []
        for url, prev_last, new_last, added_count in recently_revisited:
            first_dt, last_dt, count = merged.get(url, (None, new_last, None))
            title = extract_title_from_url(url)
            rows.append({
                'title': title,
                'first': first_dt.strftime('%Y-%m-%d %H:%M:%S UTC'),
                'last': last_dt.strftime('%Y-%m-%d %H:%M:%S UTC'),
                'count': str(count)
            })

        # compute column widths
        headers = ['Article', 'First Visit', 'Last Visit', 'Visits']
        col_widths = {
            'title': max(len(headers[0]), max(len(r['title']) for r in rows)),
            'first': max(len(headers[1]), max(len(r['first']) for r in rows)),
            'last':  max(len(headers[2]), max(len(r['last']) for r in rows)),
            'count': max(len(headers[3]), max(len(r['count']) for r in rows)),
        }

        # build separator and header lines
        sep = '+-' + '-' * col_widths['title'] + '-+-' + '-' * col_widths['first'] + '-+-' + '-' * col_widths['last'] + '-+-' + '-' * col_widths['count'] + '-+'
        header_line = f"| {headers[0].ljust(col_widths['title'])} | {headers[1].ljust(col_widths['first'])} | {headers[2].ljust(col_widths['last'])} | {headers[3].rjust(col_widths['count'])} |"

        print(f"Recently revisited {len(rows)} articles:")
        print(sep)
        print(header_line)
        print(sep)
        for r in rows:
            line = f"| {r['title'].ljust(col_widths['title'])} | {r['first'].ljust(col_widths['first'])} | {r['last'].ljust(col_widths['last'])} | {r['count'].rjust(col_widths['count'])} |"
            print(line)
        print(sep)