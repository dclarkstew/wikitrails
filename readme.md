# 🧭 WikiTrails  
Track how many unique Wikipedia articles you’ve visited in Google Chrome.

---

## 📖 Overview
**WikiTrails** is a small Python app that scans your local Chrome browsing history and tells you how many unique English Wikipedia articles you’ve read.  
It filters out non-article pages (like `Main_Page`, `Special:`, or `Talk:`), keeps timestamps of your visits, and optionally saves your results as a CSV file.

Every time you run it, WikiTrails updates a summary log — letting you see your growing collection of knowledge over time.

---

## ✨ Features
- Counts **unique English Wikipedia articles** visited in Chrome  
- Filters out admin/non-article pages automatically  
- Saves each scan as a **timestamped CSV** in your `Documents/WikiTrails` folder  
- Maintains a **summary.csv** tracking your totals over time  
- Works fully **offline** — no data ever leaves your computer  
- Cross-compatible with **Python** or standalone `.exe` builds  

---

## 🧰 Installation

### Option 1 – Python Script
Make sure you have Python 3.9+ installed.

1. Clone the repo:
   ```bash
   git clone https://github.com/<your-username>/wikitrails.git
   cd wikitrails
