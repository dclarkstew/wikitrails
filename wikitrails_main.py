import os
import wikitrails_functions as wf

# -------------------------------
# Main
# -------------------------------
def main(save_csv=False):
    try:
        history_path = wf.get_chrome_history_path()
        temp_copy = wf.copy_history_db(history_path)
        urls_with_time = wf.extract_wikipedia_urls_with_time(temp_copy)
        articles = wf.filter_article_urls(urls_with_time)

        if not articles:
            print("No Wikipedia articles found.")
            return

        count = len(articles)
        percent = wf.calc_percent_of_total(count)
        # oldest = earliest first-visit among articles; newest = latest last-visit
        oldest = min(v['first'] for v in articles.values())
        newest = max(v['last'] for v in articles.values())

        print(f"You’ve visited {count} unique English Wikipedia articles.")
        print(f"That’s about {percent}% of all English Wikipedia articles.")
        print(f"Oldest article first-visit found: {oldest.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        print(f"Most recent article visit:  {newest.strftime('%Y-%m-%d %H:%M:%S UTC')}")

        if save_csv:
            wf.save_to_csv(articles)

    except Exception as e:
        print("Error:", e)
    finally:
        if 'temp_copy' in locals() and os.path.exists(temp_copy):
            os.remove(temp_copy)

# -------------------------------
if __name__ == "__main__":
    # Toggle this True/False depending if you want a CSV
    main(save_csv=True)
