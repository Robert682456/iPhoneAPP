import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from streamlit_autorefresh import st_autorefresh
import json
import os
import requests
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="雙指標波段系統", page_icon="📈", layout="wide")

# 自動重整機制：每 5 分鐘自動刷新
st_autorefresh(interval=5 * 60 * 1000, key="auto_refresh")

# ==========================================
# 台灣/香港標準時區 (UTC+8) 輔助函式
# ==========================================
TZ_TW = timezone(timedelta(hours=8))

def get_tw_now():
    return datetime.now(timezone.utc).astimezone(TZ_TW)

# ==========================================
# 本機設定檔存取邏輯
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "user_settings.json")
NOTIFICATION_CACHE_FILE = os.path.join(BASE_DIR, "notified_cache.json")

# 固定 LINE Messaging API 設定
DEFAULT_LINE_USER_ID = "U3b50dd59c1e994993db9cb1b46f1e6d8"
DEFAULT_LINE_TOKEN = "jigettYcNnvYCQQSO7BnNwgJ42j5P99N3by9aaPbs0yk1jvV4kOcfqawoOGtKIZveCzN2PF0CUuQ0OuMjJ98sNyDwSvL15zMD+taifLuEjXS0mqAzt7xvZ5i6kwVmmTUdJa0DzgcL7Vo85FYF0eO7gdB04t89/1O/w1cDnyilFU="

DEFAULT_LIST_1 = """0050.TW,元大台灣50
2812.TW,台中銀
1101.TW,台泥
2330.TW,台積電
3008.TW,大立光
3362.TWO,先進光
1415.HK,高偉電子
2342.HK,京信通信
1729.HK,匯聚科技
VOO,VOO標普500
QQQM,QQQM納指100
SGOV,SGOV美債
2408.TW,南亞科
2371.TW,大同
6505.TW,台塑化
6147.TWO,頎邦
1504.TW,東元
2006.TW,東和鋼鐵
2633.TW,台灣高鐵
9921.TW,巨大
2610.TW,華航
1402.TW,遠東新
3376.TW,新日興
2912.TW,統一超
1216.TW,統一
3406.TW,玉晶光"""

DEFAULT_LIST_2 = """2330.TW,台積電
2454.TW,聯發科
2317.TW,鴻海
2382.TW,廣達
3231.TW,緯創
2308.TW,台達電
6669.TW,緯穎
3017.TW,奇鋐"""

DEFAULT_LIST_3 = """0050.TW,元大台灣50
0056.TW,元大高股息
00878.TW,國泰永續高股息
VOO,VOO標普500
QQQM,QQQM納指100
SGOV,SGOV美債
00719B.TW,富邦美債1-3"""

DEFAULT_LIST_INVENTORY = """0050.TW,元大台灣50"""

# ==========================================
# 🏛️ 三層分流架構標的分類（指數週線 / 個股日線 / 短債長抱）
# ==========================================
# 第一層：核心指數 ETF（週線對稱濾網：破線/站上緩衝% 或 連2週確認）
INDEX_WEEKLY_BUFFER_MAP = {
    "0050.TW": 2.0,
    "006208.TW": 2.0,
    "VOO": 2.0,
    "SPY": 2.0,
    "IVV": 2.0,
    "QQQM": 3.0,
    "QQQ": 3.0,
}

# 第三層：短天期債券 / 現金停泊池（純收息免出場，不看均線與 MACD）
SHORT_BOND_LIST = {"SGOV", "BIL", "SHV", "00719B.TW"}

def is_short_bond_asset(ticker, name=""):
    return (ticker in SHORT_BOND_LIST) or ("美債" in name and ("0-3" in name or "1-3" in name))

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if not data.get("line_token"):
                    data["line_token"] = DEFAULT_LINE_TOKEN
                if not data.get("line_user_id"):
                    data["line_user_id"] = DEFAULT_LINE_USER_ID
                data.setdefault("watchlist_inventory", DEFAULT_LIST_INVENTORY)
                # 強制設為常開，避免舊設定檔殘留 False
                data["enable_line_notify"] = True
                data["enable_daily_reports"] = True
                return data
        except Exception:
            pass
    return {
        "search_ticker": "",
        "search_name": "",
        "market_ticker": "0050.TW",
        "current_group": "自選股 1",
        "watchlist_1": DEFAULT_LIST_1,
        "watchlist_2": DEFAULT_LIST_2,
        "watchlist_3": DEFAULT_LIST_3,
        "watchlist_inventory": DEFAULT_LIST_INVENTORY,
        "line_token": DEFAULT_LINE_TOKEN,
        "line_user_id": DEFAULT_LINE_USER_ID,
        "enable_line_notify": True,
        "enable_daily_reports": True
    }

def save_settings():
    settings = {
        "search_ticker": st.session_state.search_ticker,
        "search_name": st.session_state.search_name,
        "market_ticker": st.session_state.get("market_ticker_input", "0050.TW"),
        "current_group": st.session_state.get("current_group_choice", "自選股 1"),
        "watchlist_1": st.session_state.get("watchlist_1_text", DEFAULT_LIST_1),
        "watchlist_2": st.session_state.get("watchlist_2_text", DEFAULT_LIST_2),
        "watchlist_3": st.session_state.get("watchlist_3_text", DEFAULT_LIST_3),
        "watchlist_inventory": st.session_state.get("watchlist_inventory_text", DEFAULT_LIST_INVENTORY),
        "line_token": st.session_state.get("line_token_input") or DEFAULT_LINE_TOKEN,
        "line_user_id": st.session_state.get("line_user_id_input") or DEFAULT_LINE_USER_ID,
        "enable_line_notify": st.session_state.get("enable_line_notify_input", True),
        "enable_daily_reports": st.session_state.get("enable_daily_reports_input", True)
    }
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False)
    except Exception:
        pass

settings = load_settings()

if 'selected_ticker' not in st.session_state:
    st.session_state.selected_ticker = None
if 'search_ticker' not in st.session_state:
    st.session_state.search_ticker = settings.get("search_ticker", "")
if 'search_name' not in st.session_state:
    st.session_state.search_name = settings.get("search_name", "")
if 'market_ticker_input' not in st.session_state:
    st.session_state.market_ticker_input = settings.get("market_ticker", "0050.TW")
if 'current_group_choice' not in st.session_state:
    st.session_state.current_group_choice = settings.get("current_group", "自選股 1")
if 'watchlist_1_text' not in st.session_state:
    st.session_state.watchlist_1_text = settings.get("watchlist_1", DEFAULT_LIST_1)
if 'watchlist_2_text' not in st.session_state:
    st.session_state.watchlist_2_text = settings.get("watchlist_2", DEFAULT_LIST_2)
if 'watchlist_3_text' not in st.session_state:
    st.session_state.watchlist_3_text = settings.get("watchlist_3", DEFAULT_LIST_3)
if 'watchlist_inventory_text' not in st.session_state:
    st.session_state.watchlist_inventory_text = settings.get("watchlist_inventory", DEFAULT_LIST_INVENTORY)
if 'line_token_input' not in st.session_state:
    st.session_state.line_token_input = settings.get("line_token") or DEFAULT_LINE_TOKEN
if 'line_user_id_input' not in st.session_state:
    st.session_state.line_user_id_input = settings.get("line_user_id") or DEFAULT_LINE_USER_ID
if 'enable_line_notify_input' not in st.session_state:
    st.session_state.enable_line_notify_input = settings.get("enable_line_notify", True)
if 'enable_daily_reports_input' not in st.session_state:
    st.session_state.enable_daily_reports_input = settings.get("enable_daily_reports", True)

def update_selected_from_search():
    val = st.session_state.search_ticker.strip().upper()
    if val:
        st.session_state.selected_ticker = val
    save_settings()

def update_other_inputs():
    save_settings()

def parse_watchlist(text):
    watchlist = {}
    for line in text.strip().split('\n'):
        if ',' in line:
            ticker, name = line.split(',', 1)
            watchlist[ticker.strip()] = name.strip()
    return watchlist

# ==========================================
# 🎯 全域搜尋變數
# ==========================================
temp_ticker = st.session_state.search_ticker.strip().upper()
temp_name = st.session_state.search_name.strip()

# ==========================================
# LINE Messaging API 推播
# ==========================================
def send_line_message(token, user_id, message_text):
    if not token or not user_id: return False, "缺少 Token 或 User ID"
    url = "https://api.line.me/v2/bot/message/push"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token.strip()}"}
    payload = {"to": user_id.strip(), "messages": [{"type": "text", "text": message_text}]}
    try:
        res = requests.post(url, headers=headers, json=payload, timeout=8)
        return (True, "推播成功") if res.status_code == 200 else (False, f"HTTP {res.status_code}")
    except Exception as e:
        return False, str(e)

def load_notified_cache():
    if os.path.exists(NOTIFICATION_CACHE_FILE):
        try:
            with open(NOTIFICATION_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except: pass
    return {}

def save_notified_cache(cache):
    try:
        with open(NOTIFICATION_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except: pass

def build_morning_report(df_results, market_trend, group_name):
    now_tw = get_tw_now()
    today_str = now_tw.strftime("%Y-%m-%d")
    m_status = market_trend['status'] if market_trend else "維持觀察"
    m_advice = market_trend['advice'] if market_trend else "無大盤資料"
    up_stocks = df_results[df_results['建議'].str.contains("買進|單筆買回|試單買回|補滿|走勢向上|加碼|醞釀", na=False)] if not df_results.empty else pd.DataFrame()
    items_text = [f"• {row['代碼']} {row['名稱']}: {row['建議']}" for _, row in up_stocks.head(6).iterrows()] if not up_stocks.empty else ["• 目前無多頭買進標的，多看少做。"]
    return f"🌅【雙指標系統 - 每日盤前早報】\n━━━━━━━━━━━━━━\n📅 日期：{today_str} (08:45 早報)\n📁 組合：{group_name}\n\n🧭 大盤資金水位：\n狀態：{m_status}\n指引：{m_advice}\n\n⭐ 盤前多方焦點標的：\n{chr(10).join(items_text)}\n━━━━━━━━━━━━━━\n💡 提醒：若有觸發日MACD金叉，系統將於盤中即時推播。"

def build_evening_report(df_results, group_name):
    now_tw = get_tw_now()
    today_str = now_tw.strftime("%Y-%m-%d")
    total_count = len(df_results)
    buy_cnt = len(df_results[df_results['建議'].str.contains("買進|單筆買回|試單買回|補滿|走勢向上|醞釀", na=False)]) if not df_results.empty else 0
    sell_cnt = len(df_results[df_results['建議'].str.contains("賣出|逃命", na=False)]) if not df_results.empty else 0
    hold_cnt = len(df_results[df_results['建議'].str.contains("續抱|核心", na=False)]) if not df_results.empty else 0
    empty_cnt = len(df_results[df_results['建議'].str.contains("空手|空頭觀望|假金叉|突破觀察", na=False)]) if not df_results.empty else 0
    action_items = [f"• {row['代碼']} {row['名稱']}: {row['最新動態']} ({row['建議']})" for _, row in df_results.iterrows() if row['最新動態'] != "-"] if not df_results.empty else ["• 今日無新增交叉訊號。"]
    return f"🌆【雙指標系統 - 每日盤後總結】\n━━━━━━━━━━━━━━\n📅 日期：{today_str} (13:45 盤後)\n📁 組合：{group_name} (共 {total_count} 檔)\n\n📊 盤後狀態分佈：\n🟢 買進建倉/向上：{buy_cnt} 檔\n🟢 多頭持股續抱：{hold_cnt} 檔\n🔴 賣出/逃命防守：{sell_cnt} 檔\n⚪ 空手觀望：{empty_cnt} 檔\n\n⚡ 今日關鍵動態事件：\n{chr(10).join(action_items[:6])}\n━━━━━━━━━━━━━━\n📋 完整日誌可至『深度分析』匯出 CSV 進行盤後覆盤。"

def check_and_notify_signals(df_results, market_trend, group_name):
    token = (st.session_state.line_token_input or DEFAULT_LINE_TOKEN).strip()
    user_id = (st.session_state.line_user_id_input or DEFAULT_LINE_USER_ID).strip()
    if not token or not user_id: return
    cache = load_notified_cache()
    now_tw = get_tw_now()
    today_str = now_tw.strftime("%Y-%m-%d")
    now_time_str = now_tw.strftime("%H:%M:%S")

    if st.session_state.enable_line_notify_input and not df_results.empty:
        for _, row in df_results.iterrows():
            ticker, name, curr_rec, actions, price_info, reason = row['代碼'], row['名稱'], row['建議'], row['最新動態'], row['收盤價(漲跌)'], row['詳細判定原因']
            item_cache = cache.get(ticker, {"last_rec": "", "last_gc_date": "", "last_div_date": "", "last_0050_buy_date": ""})
            prev_rec = item_cache.get("last_rec", "")
            
            if "單筆買回" in curr_rec and item_cache.get("last_0050_buy_date") != today_str:
                if send_line_message(token, user_id, f"🎯【雙指標系統 - 指數週線單筆買回訊號】\n標的：{ticker} {name}\n訊號：{curr_rec}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")[0]:
                    item_cache["last_0050_buy_date"] = today_str
            elif "買進" in curr_rec and "買進" not in prev_rec and "醞釀" not in curr_rec:
                send_line_message(token, user_id, f"🟢【雙指標系統 - 買進警報】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")
            elif "醞釀" in curr_rec and "醞釀" not in prev_rec:
                send_line_message(token, user_id, f"💡【雙指標系統 - 醞釀買進預警】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")
            elif "賣出" in curr_rec and "賣出" not in prev_rec:
                send_line_message(token, user_id, f"🔴【雙指標系統 - 賣出警報】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")
            elif "假金叉" in curr_rec and "假金叉" not in prev_rec:
                send_line_message(token, user_id, f"⚠️【雙指標系統 - 逃命波防禦】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")
            elif "假死叉" in curr_rec and "假死叉" not in prev_rec:
                send_line_message(token, user_id, f"🛡️【雙指標系統 - 洗盤陷阱防禦】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")
            elif "突破觀察" in curr_rec and "突破觀察" not in prev_rec:
                send_line_message(token, user_id, f"🟡【雙指標系統 - 假突破防禦】\n標的：{ticker} {name}\n現價：{price_info}\n原因：{reason}\n時間：{now_time_str}")

            item_cache["last_rec"] = curr_rec
            cache[ticker] = item_cache

    if st.session_state.enable_daily_reports_input and not df_results.empty:
        curr_min = now_tw.hour * 60 + now_tw.minute
        if 525 <= curr_min <= 535 and cache.get("last_morning_report_date") != today_str:
            if send_line_message(token, user_id, build_morning_report(df_results, market_trend, group_name))[0]: cache["last_morning_report_date"] = today_str
        if 820 <= curr_min <= 835 and cache.get("last_evening_report_date") != today_str:
            if send_line_message(token, user_id, build_evening_report(df_results, group_name))[0]: cache["last_evening_report_date"] = today_str
    save_notified_cache(cache)

hide_st_style = """
            <style>
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            header {visibility: hidden;}
            .block-container { padding-top: 1rem; padding-bottom: 0rem; }
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)

# ==========================================
# 🏛️ 第一層引擎：核心指數 ETF 週線對稱濾網（週 20MA + 週 MACD OSC）
# ==========================================
def evaluate_index_weekly_signal(
    c_close, p_close, c_open, c_ma20, p_ma20, c_osc, p_osc, c_dif, p_dif,
    was_holding=True, is_intraday_week=False, ticker="0050.TW", buffer_pct=2.0
):
    """
    第一層：核心指數 ETF 週線對稱波段策略（建議二：實測報酬風險比最佳）
    - 賣出：週K < 週20MA 且 週OSC < 0，並滿足「深破 > buffer_pct%」或「連2週收破」
    - 買回：週K > 週20MA 且 動能轉正/轉強，並滿足「站上 > buffer_pct%」或「連2週站上」
    """
    dif_arrow = "↗" if c_dif > p_dif else "↘"
    osc_arrow = "↗" if c_osc > p_osc else "↘"
    buf_label = f"{buffer_pct:.0f}%"
    tag = f"[週DIF:{c_dif:.2f}{dif_arrow} | 週OSC:{c_osc:.2f}{osc_arrow} | 週20MA:{c_ma20:.2f}]"
    friday_note = "（本週尚未收盤，請以週五定盤為準）" if is_intraday_week else ""

    is_above_ma20 = (c_close > c_ma20)
    is_below_ma20 = (c_close < c_ma20)
    is_osc_pos = (c_osc > 0)
    is_osc_neg = (c_osc < 0)
    is_red_k = (c_close >= c_open)
    is_osc_turn_pos = (p_osc <= 0) and (c_osc > 0)
    is_osc_strengthen = (c_osc > p_osc)

    # 賣出端雙層防雙巴濾網
    break_pct = ((c_ma20 - c_close) / c_ma20) * 100 if c_ma20 > 0 else 0.0
    is_deep_break = (c_close < c_ma20 * (1.0 - buffer_pct / 100.0))
    was_prev_week_broken = (p_close < p_ma20) and (p_osc < 0)

    # 買回端對稱濾網（站上 > buffer_pct% 或 連續 2 週站上）
    above_pct = ((c_close - c_ma20) / c_ma20) * 100 if c_ma20 > 0 else 0.0
    is_strong_break = (c_close > c_ma20 * (1.0 + buffer_pct / 100.0))
    was_prev_week_above = (p_close > p_ma20)
    momentum_ok = is_osc_turn_pos or (is_red_k and (is_osc_pos or is_osc_strengthen))

    # 1. 持有狀態（在庫存清單中）
    if was_holding:
        if is_above_ma20 and is_osc_pos:
            return "🟢 多頭續抱區 (指數週線)", f"{tag} 週K收在 20MA 之上且週 MACD 維持紅柱，安心續抱（每月定期定額不停扣）。{friday_note}"
        elif is_below_ma20 and is_osc_neg:
            if is_deep_break:
                return f"🔴 賣出訊號 (週線深破>{buf_label})", f"{tag} 【對稱防禦：深破{buf_label}】週K實體收破 20MA 達 {break_pct:.2f}% (>{buf_label}) 且週 MACD 綠柱，次週一執行賣出至短債/現金池（定期定額不停扣）！{friday_note}"
            elif was_prev_week_broken:
                return "🔴 賣出訊號 (週線連2週確認)", f"{tag} 【對稱防禦：連2週破線】已連續 2 週收破 20MA 且週 MACD 維持綠柱，確認轉弱，次週一執行賣出至短債/現金池（定期定額不停扣）！{friday_note}"
            else:
                return "🛡️ 假跌破/洗盤 (微幅破線第1週)", f"{tag} 【雙層防禦緩衝】僅微幅跌破 20MA {break_pct:.2f}% (≤{buf_label}) 且為第 1 週，暫不賣出避免隔週雙巴，觀察下週是否站回！{friday_note}"
        else:
            return "🛡️ 假跌破/洗盤 (週線防禦)", f"{tag} 【過濾雜訊】僅符合單一條件，不動如山、忽略雜訊，不賣出避免被巴頭！{friday_note}"

    # 2. 空手狀態（未在庫存清單，現金/短債池待機）
    else:
        if is_above_ma20 and momentum_ok:
            if is_strong_break:
                return f"🎯 單筆買回 (週線強勢站上>{buf_label})", f"{tag} 【對稱濾網：站上>{buf_label}】週K強勢站上 20MA 達 +{above_pct:.2f}% (>{buf_label}) 且週動能轉正/轉強，次週一將現金/短債池 100% 單筆買回 {ticker}！{friday_note}"
            elif was_prev_week_above:
                return "🎯 單筆買回 (週線連2週站穩)", f"{tag} 【對稱濾網：連2週站上】已連續 2 週收在 20MA 之上且週動能轉正/轉強，確認突破有效，次週一將現金/短債池 100% 單筆買回 {ticker}！{friday_note}"
            else:
                return "🟡 突破觀察 (微幅站上第1週)", f"{tag} 【防假突破濾網】僅微幅站上 20MA +{above_pct:.2f}% (≤{buf_label}) 且為第 1 週，暫不追高避免假反彈雙巴，觀察下週是否連 2 週站穩！{friday_note}"
        elif is_below_ma20 and is_osc_neg:
            return "⚪ 空頭觀望區 (指數週線)", f"{tag} 週K壓在 20MA 之下且週 MACD 綠柱延伸，維持短債/現金池待機（僅靠每月定期定額低檔累積）。{friday_note}"
        else:
            return "🛡️ 假跌破/洗盤 (週線觀察)", f"{tag} 訊號尚未達買回條件，短債/現金池暫不動、持續觀察。{friday_note}"

# ==========================================
# 🎯 核心決策判斷引擎：MACD + 雙向洗盤防禦 + KD提前預警 + DIF 15%衰退停利
# ==========================================
def evaluate_strategy_signal(
    curr_close, prev_close, c_ma10, c_ma20, p_ma20, c_hist, c_dif, p_dif, c_k, c_d, p_k, p_d, is_buy_and_hold, was_holding=True,
    ticker="", p_hist=0.0, atr_pct=2.0
):
    dif_arrow = "↗" if c_dif > p_dif else "↘"
    dif_tag = f"[DIF: {c_dif:.2f} {dif_arrow}]"

    if is_buy_and_hold:
        return "🔵 長期持有 (短債收息池)", "【第三層：短債長抱】現金停泊與收息資產，不受短期均線與 MACD 波動影響，免出場續抱。"

    is_macd_bullish = (c_hist > 0)
    is_macd_bearish = (c_hist < 0)
    is_above_20ma = (curr_close > c_ma20)
    is_red_or_flat = (curr_close >= prev_close)
    is_ma20_rising = (c_ma20 >= p_ma20)

    # 動態 ATR% 緩衝計算（優化 4）：穩健股 2.0%；高動能股(ATR≥3.5%) 採 0.5*ATR%（上限 4.0%）
    sell_buffer_pct = min(4.0, max(2.0, atr_pct * 0.5)) if atr_pct >= 3.5 else 2.0
    above_20ma_pct = ((curr_close - c_ma20) / c_ma20) * 100 if c_ma20 > 0 else 0.0
    below_20ma_pct = ((c_ma20 - curr_close) / c_ma20) * 100 if c_ma20 > 0 else 0.0
    is_deep_break_20ma = (below_20ma_pct > sell_buffer_pct)

    # 洗盤防禦濾網 (容忍1.5%刺穿，或當日收紅/平盤)
    is_defending_10ma = (curr_close > c_ma10 * 0.985) or is_red_or_flat

    # KD 提前預警條件
    is_kd_golden_cross = (p_k <= p_d) and (c_k > c_d)
    is_kd_low_zone = (c_k < 50) and (c_d < 50)
    is_above_10ma = (curr_close > c_ma10)

    # ---------------------------------------------------------
    # A. 買進 / 續抱條件 (MACD 紅柱 且 在 20MA 之上)
    # ---------------------------------------------------------
    if is_macd_bullish and is_above_20ma:
        if was_holding:
            # 波段續抱中，若 DIF 衰退達 15%，提前賣出
            if c_dif < (p_dif * 0.85) and p_dif > 0:
                return "🔴 賣出 (DIF反轉向下)", f"{dif_tag} 雖然 MACD 仍為紅柱，但 DIF 已領先反轉向下且衰退達 15%，動能顯著轉弱，建議逢高賣出停利。"
            else:
                return "🟢 波段續抱 (多頭格局)", f"{dif_tag} 日 MACD 維持紅柱且股價在 20MA({c_ma20:.2f}) 之上，安全抱牢（動態破線緩衝 {sell_buffer_pct:.1f}%）。"
        else:
            # 優化 1：2日站穩 + 收紅/平盤 + (站上月線≥1% 或 月線上彎)
            if prev_close >= p_ma20:
                if not is_red_or_flat:
                    return "🟡 突破觀察 (收黑不追高)", f"{dif_tag} 【防弱勢搶買】雖連 2 日在 20MA({c_ma20:.2f}) 之上，但當日收黑下跌，暫不進場，待收紅轉強再買！"
                elif (above_20ma_pct >= 1.0) or is_ma20_rising:
                    return "🟢 買進 (MACD金叉+收紅站穩月線)", f"{dif_tag} 日 MACD 紅柱、當日收紅/平盤且連續站穩 20MA({c_ma20:.2f}, +{above_20ma_pct:.1f}%)，順勢買進。"
                else:
                    return "🟡 突破觀察 (貼線未上彎)", f"{dif_tag} 【防貼線洗盤】僅微幅站上 20MA +{above_20ma_pct:.2f}% (<1%) 且月線尚未上彎，續觀察待表態。"
            else:
                return "🟡 突破觀察 (待站穩月線)", f"{dif_tag} 【防假突破】MACD 翻紅且單日突破 20MA({c_ma20:.2f})，需待明日收紅確認站穩，暫不追高！"

    # ---------------------------------------------------------
    # B. MACD 仍紅柱，但股價落於 20MA 之下（優化 3 + 4 + 方案B底部試單保護）
    # ---------------------------------------------------------
    elif is_macd_bullish and not is_above_20ma:
        if was_holding:
            if prev_close >= p_ma20:
                # 剛跌破 20MA 第 1 日
                if is_deep_break_20ma:
                    return "🔴 賣出 (深破月線)", f"{dif_tag} 【動態緩衝 {sell_buffer_pct:.1f}%】單日重挫收破 20MA({c_ma20:.2f}) 達 {below_20ma_pct:.2f}% (>{sell_buffer_pct:.1f}%)，果斷防守賣出。"
                else:
                    return "🛡️ 震盪續抱 (破月線第1日觀察)", f"{dif_tag} 【動態緩衝 {sell_buffer_pct:.1f}%】雖跌破 20MA({c_ma20:.2f}) {below_20ma_pct:.2f}% (≤{sell_buffer_pct:.1f}%)，但 MACD 仍紅柱且為第 1 日，暫不砍出避免洗盤，觀察明日是否站回！"
            else:
                # 方案 B：底部試單挑戰月線保護（10MA < 股價 < 20MA，且收紅或 DIF 向上）
                if is_above_10ma and (c_ma10 < c_ma20) and (is_red_or_flat or c_dif > p_dif):
                    return "🟢 震盪續抱 (底部試單挑戰月線)", f"{dif_tag} 【底部試單保護】MACD 已翻紅、股價守穩 10MA({c_ma10:.2f}) 持續挑戰 20MA({c_ma20:.2f})，續抱觀察。"
                # 已連續 2 日收破 20MA
                return "🔴 賣出 (連2日破月線)", f"{dif_tag} 已連續 2 日收破 20MA({c_ma20:.2f})，確認轉弱，依防守紀律賣出。"
        else:
            return "⚠️ 假金叉排除 (空手觀望)", f"{dif_tag} 【逃命波陷阱】日 MACD 雖收斂翻紅，但股價受制於 20MA({c_ma20:.2f}) 之下，判定為弱勢反彈，維持空手不接刀！"

    # ---------------------------------------------------------
    # C. MACD 死叉 (綠柱) 處理與【提前預警】、【高檔洗盤防禦】、【底部試單保護】
    # ---------------------------------------------------------
    elif is_macd_bearish:
        if was_holding:
            if is_above_20ma and is_defending_10ma:
                return "🟢 震盪續抱 (假死叉防禦)", f"{dif_tag} 【洗盤防禦】MACD 雖翻綠，但當日未實質破線或呈上漲態勢，判定為高檔震盪洗盤，堅定抱牢！"
            elif (prev_close < p_ma20) and is_above_10ma and (is_red_or_flat or c_dif > p_dif):
                return "🟢 震盪續抱 (底部試單守10MA)", f"{dif_tag} 【底部試單保護】試單部位守穩 10MA({c_ma10:.2f}) 且動能收斂轉強，續抱挑戰月線，跌破 10MA 再停損！"
            else:
                if prev_close < p_ma20 and not is_above_10ma:
                    return "🔴 賣出 (底部試單跌破10MA)", f"{dif_tag} 底部試單跌破 10MA({c_ma10:.2f}) 防守線，依紀律停損退場。"
                return "🔴 賣出 (MACD死叉+破線)", f"{dif_tag} MACD 死叉且股價實質跌破防守均線，動能轉空，果斷賣出停利/停損。"
        else:
            if is_kd_golden_cross and is_kd_low_zone and is_above_10ma:
                return "💡 醞釀買進 (KD金叉+站上10MA)", f"{dif_tag} 【提前預警】MACD 雖未金叉，但低檔 KD 已率先轉強且股價站上 10MA({c_ma10:.2f})，動能收斂，可準備小量試單佈局！"
            else:
                return "⚪ 空手觀望 (空頭格局)", f"{dif_tag} 日 MACD 維持綠柱空頭排列，保留現金，耐心等待買點。"

    return "⚪ 狀態未明", "無明確訊號。"

@st.cache_data(ttl=300)
def get_market_trend(ticker):
    try:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        if df.empty: return None
        close = df['Close'][ticker] if isinstance(df.columns, pd.MultiIndex) else df['Close']
        close = close.dropna()
        ema12, ema26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
        dif = ema12 - ema26
        dea = dif.ewm(span=9, adjust=False).mean()
        hist = dif - dea 
        curr_hist, prev_hist = hist.iloc[-1], hist.iloc[-2]
        if curr_hist > 0 and curr_hist > prev_hist: return {"status": "🟢 多頭擴張", "advice": "大盤趨勢向上，部位可適度放大至 80%~100%。", "color": "#e8f5e9"}
        elif curr_hist > 0 and curr_hist <= prev_hist: return {"status": "🟡 高檔震盪 (柱狀收斂)", "advice": "大盤動能減弱，維持現有持股，嚴格挑選帶量標的。", "color": "#fff8e1"}
        elif curr_hist < 0 and curr_hist > prev_hist: return {"status": "🟡 跌深反彈 (水下金叉)", "advice": "大盤有落底跡象，小量試單，嚴設前低停損。", "color": "#fff8e1"}
        else: return {"status": "🔴 空頭發散", "advice": "大盤趨勢向下，總部位降至 30% 以下，保本為主。", "color": "#ffebee"}
    except: return None

@st.cache_data(ttl=300)
def analyze_signals_comprehensive(watchlist, inventory_tickers=()):
    results = []
    for ticker, name in watchlist.items():
        try:
            df_d = yf.download(ticker, period="1y", interval="1d", progress=False)
            is_in_inventory = (ticker in inventory_tickers)
            holding_status = "📦 庫存" if is_in_inventory else "👀 非庫存"
            if df_d.empty or len(df_d) < 35:
                results.append({"代碼": ticker, "名稱": name, "持倉狀態": holding_status, "收盤價(漲跌)": "⚠️ 無資料", "股性模式": "⚪ 未知", "股性類別": "未知", "建議": "⚪ 未知", "最新動態": "-", "詳細判定原因": "無足夠日 K 線資料", "Yahoo股市": f"https://finance.yahoo.com/quote/{ticker}"})
                continue
            close_d = df_d['Close'][ticker] if isinstance(df_d.columns, pd.MultiIndex) else df_d['Close']
            high_d = df_d['High'][ticker] if isinstance(df_d.columns, pd.MultiIndex) else df_d['High']
            low_d = df_d['Low'][ticker] if isinstance(df_d.columns, pd.MultiIndex) else df_d['Low']
            close_d, high_d, low_d = close_d.dropna(), high_d.dropna(), low_d.dropna()

            atr14 = (high_d - low_d).rolling(14).mean().iloc[-1]
            curr_close, prev_close = close_d.iloc[-1], close_d.iloc[-2]
            atr_pct = (atr14 / curr_close) * 100 if curr_close > 0 else 0
            change_pct = ((curr_close - prev_close) / prev_close) * 100
            price_display = f"🔺 {curr_close:.2f} (+{change_pct:.2f}%)" if change_pct > 0 else f"🔻 {curr_close:.2f} ({change_pct:.2f}%)" if change_pct < 0 else f"➖ {curr_close:.2f} (0.00%)"

            # ---------------------------------------------------------
            # 第一層：核心指數 ETF（週線對稱濾網：0050 / VOO / QQQM 等）
            # ---------------------------------------------------------
            if ticker in INDEX_WEEKLY_BUFFER_MAP:
                buf_pct = INDEX_WEEKLY_BUFFER_MAP[ticker]
                df_w = yf.download(ticker, period="2y", interval="1wk", progress=False)
                if not df_w.empty and len(df_w) >= 35:
                    if isinstance(df_w.columns, pd.MultiIndex):
                        df_w.columns = df_w.columns.get_level_values(0)
                    df_w = df_w.dropna()
                    w_close = df_w['Close']
                    w_open = df_w['Open']
                    w_ma20 = w_close.rolling(20).mean()
                    w_dif = w_close.ewm(span=12, adjust=False).mean() - w_close.ewm(span=26, adjust=False).mean()
                    w_dea = w_dif.ewm(span=9, adjust=False).mean()
                    w_osc = w_dif - w_dea

                    cw_close, pw_close = w_close.iloc[-1], w_close.iloc[-2]
                    cw_open = w_open.iloc[-1]
                    cw_ma20, pw_ma20 = w_ma20.iloc[-1], w_ma20.iloc[-2]
                    cw_osc, pw_osc = w_osc.iloc[-1], w_osc.iloc[-2]
                    cw_dif, pw_dif = w_dif.iloc[-1], w_dif.iloc[-2]

                    w_date_str = w_close.index[-1].strftime('%m/%d')
                    actions = []
                    if pw_osc <= 0 and cw_osc > 0: actions.append(f"週MACD剛金叉 ({w_date_str})")
                    elif pw_osc >= 0 and cw_osc < 0: actions.append(f"週MACD剛死叉 ({w_date_str})")

                    is_intraday_week = (get_tw_now().weekday() < 4)
                    rec_text, detail_reason = evaluate_index_weekly_signal(
                        cw_close, pw_close, cw_open, cw_ma20, pw_ma20, cw_osc, pw_osc, cw_dif, pw_dif,
                        was_holding=is_in_inventory, is_intraday_week=is_intraday_week,
                        ticker=ticker, buffer_pct=buf_pct
                    )
                    results.append({"代碼": ticker, "名稱": name, "持倉狀態": holding_status, "收盤價(漲跌)": price_display, "股性模式": f"🏛️ 指數週線(±{buf_pct:.0f}%/2週)", "股性類別": "指數週線", "建議": rec_text, "最新動態": " / ".join(actions) if actions else "-", "詳細判定原因": detail_reason, "Yahoo股市": f"https://finance.yahoo.com/quote/{ticker}"})
                    continue

            # ---------------------------------------------------------
            # 第三層：短天期債券 / 現金停泊池（純收息免出場）
            # ---------------------------------------------------------
            is_short_bond = is_short_bond_asset(ticker, name)
            if is_short_bond:
                results.append({
                    "代碼": ticker, "名稱": name, "持倉狀態": holding_status, "收盤價(漲跌)": price_display,
                    "股性模式": "💰 短債長抱·收息池", "股性類別": "短債長抱",
                    "建議": "🔵 長期持有 (短債收息池)", "最新動態": "-",
                    "詳細判定原因": "【第三層：短債長抱】現金停泊與收息資產，不受短期均線與 MACD 波動影響，免出場續抱。",
                    "Yahoo股市": f"https://finance.yahoo.com/quote/{ticker}"
                })
                continue

            # ---------------------------------------------------------
            # 第二層：個股日線波段（日 MACD + 20MA/10MA + KD預警 + DIF 15%停利）
            # ---------------------------------------------------------
            stock_profile = f"🚀 個股日線·動能({atr_pct:.1f}%)" if (atr_pct >= 3.5) else f"📈 個股日線·穩健({atr_pct:.1f}%)"
            stock_category = "高動能型" if (atr_pct >= 3.5) else "穩健型"

            ma10_d = close_d.rolling(10).mean()
            ma20_d = close_d.rolling(20).mean()
            ema12_d, ema26_d = close_d.ewm(span=12, adjust=False).mean(), close_d.ewm(span=26, adjust=False).mean()
            dif_d = ema12_d - ema26_d
            hist_d = dif_d - dif_d.ewm(span=9, adjust=False).mean()

            # KD計算
            low_min = low_d.rolling(window=9, min_periods=1).min()
            high_max = high_d.rolling(window=9, min_periods=1).max()
            rsv_d = (close_d - low_min) / (high_max - low_min) * 100
            k_d = rsv_d.ewm(com=2, adjust=False).mean()
            d_d = k_d.ewm(com=2, adjust=False).mean()

            curr_ma10_d = ma10_d.iloc[-1]
            curr_ma20_d, prev_ma20_d = ma20_d.iloc[-1], ma20_d.iloc[-2]
            curr_hist_d, prev_hist_d = hist_d.iloc[-1], hist_d.iloc[-2]
            c_dif_d, p_dif_d = dif_d.iloc[-1], dif_d.iloc[-2]
            c_k, c_d = k_d.iloc[-1], d_d.iloc[-1]
            p_k, p_d = k_d.iloc[-2], d_d.iloc[-2]

            last_date_str = close_d.index[-1].strftime('%m/%d')
            actions = []
            if prev_hist_d <= 0 and curr_hist_d > 0: actions.append(f"日MACD剛金叉 ({last_date_str})")
            elif prev_hist_d >= 0 and curr_hist_d < 0: actions.append(f"日MACD剛死叉 ({last_date_str})")
            elif p_k <= p_d and c_k > c_d: actions.append(f"日KD剛金叉 ({last_date_str})")

            rec_text, detail_reason = evaluate_strategy_signal(
                curr_close, prev_close, curr_ma10_d, curr_ma20_d, prev_ma20_d, curr_hist_d, c_dif_d, p_dif_d, c_k, c_d, p_k, p_d,
                is_buy_and_hold=False, was_holding=is_in_inventory, ticker=ticker, p_hist=prev_hist_d, atr_pct=atr_pct
            )

            results.append({"代碼": ticker, "名稱": name, "持倉狀態": holding_status, "收盤價(漲跌)": price_display, "股性模式": stock_profile, "股性類別": stock_category, "建議": rec_text, "最新動態": " / ".join(actions) if actions else "-", "詳細判定原因": detail_reason, "Yahoo股市": f"https://finance.yahoo.com/quote/{ticker}"})
        except:
            is_in_inventory = (ticker in inventory_tickers)
            holding_status = "📦 庫存" if is_in_inventory else "👀 非庫存"
            results.append({"代碼": ticker, "名稱": name, "持倉狀態": holding_status, "收盤價(漲跌)": "⚠️ 錯誤", "股性模式": "⚪ 異常", "股性類別": "未知", "建議": "⚪ 未知", "最新動態": "-", "詳細判定原因": "抓取異常", "Yahoo股市": f"https://finance.yahoo.com/quote/{ticker}"})
            continue

    df_results = pd.DataFrame(results)
    if not df_results.empty:
        def get_sort_rank(row):
            if "單筆買回" in row['建議']: return 0
            elif "買進" in row['建議'] and "醞釀" not in row['建議']: return 1
            elif "醞釀買進" in row['建議']: return 2
            elif "續抱" in row['建議'] or "假跌破" in row['建議']: return 3
            elif "長期持有" in row['建議']: return 4
            elif "賣出" in row['建議']: return 5
            elif "假金叉" in row['建議'] or "假死叉" in row['建議']: return 6
            elif "突破觀察" in row['建議']: return 7
            elif "空手" in row['建議'] or "空頭觀望" in row['建議']: return 8
            else: return 9
        df_results['SortRank'] = df_results.apply(get_sort_rank, axis=1)
        df_results = df_results.sort_values(by=['SortRank', '代碼']).drop(columns=['SortRank']).reset_index(drop=True)
    return df_results

@st.cache_data(ttl=300)
def generate_historical_signals_table(ticker, name, start_date, end_date):
    if ticker in INDEX_WEEKLY_BUFFER_MAP:
        buf_pct = INDEX_WEEKLY_BUFFER_MAP[ticker]
        fetch_start = start_date - timedelta(days=450)
        fetch_end = end_date + timedelta(days=7)
        df_w = yf.download(ticker, start=fetch_start.strftime('%Y-%m-%d'), end=fetch_end.strftime('%Y-%m-%d'), interval="1wk", progress=False)
        if df_w.empty or len(df_w) < 35: return pd.DataFrame(), None
        if isinstance(df_w.columns, pd.MultiIndex): df_w.columns = df_w.columns.get_level_values(0)
        df_w = df_w.dropna()

        close, open_p = df_w['Close'], df_w['Open']
        ma20 = close.rolling(20).mean()
        dif = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
        dea = dif.ewm(span=9, adjust=False).mean()
        osc = dif - dea

        trading_dates_forward = [d_dt for d_dt in df_w.index if d_dt.date() <= end_date]
        trading_dates_forward.sort()

        sim_holding = True
        all_computed_records = []
        for dt in trading_dates_forward:
            loc = df_w.index.get_loc(dt)
            if loc < 30: continue
            c_close, p_close, c_open = close.iloc[loc], close.iloc[loc - 1], open_p.iloc[loc]
            c_ma20, p_ma20 = ma20.iloc[loc], ma20.iloc[loc - 1]
            c_osc, p_osc = osc.iloc[loc], osc.iloc[loc - 1]
            c_dif, p_dif = dif.iloc[loc], dif.iloc[loc - 1]

            change_pct = ((c_close - p_close) / p_close) * 100
            price_display = f"🔺 {c_close:.2f} (+{change_pct:.2f}%)" if change_pct > 0 else f"🔻 {c_close:.2f} ({change_pct:.2f}%)" if change_pct < 0 else f"➖ {c_close:.2f} (0.00%)"
            date_str, date_short = dt.strftime('%Y/%m/%d'), dt.strftime('%m/%d')
            actions = []
            if p_osc <= 0 and c_osc > 0: actions.append(f"週MACD剛金叉 ({date_short})")
            elif p_osc >= 0 and c_osc < 0: actions.append(f"週MACD剛死叉 ({date_short})")

            rec_text, detail_reason = evaluate_index_weekly_signal(
                c_close, p_close, c_open, c_ma20, p_ma20, c_osc, p_osc, c_dif, p_dif, was_holding=sim_holding, is_intraday_week=False,
                ticker=ticker, buffer_pct=buf_pct
            )
            if "單筆買回" in rec_text or "多頭續抱" in rec_text:
                sim_holding = True
            elif "賣出訊號" in rec_text:
                sim_holding = False

            if start_date <= dt.date() <= end_date:
                all_computed_records.append({"日期": date_str + " (週)", "代碼": ticker, "名稱": name, "收盤價(漲跌)": price_display, "股性模式": f"🏛️ 指數週線(±{buf_pct:.0f}%/2週)", "建議": rec_text, "最新動態": " / ".join(actions) if actions else "-", "詳細判定原因": detail_reason})

        all_computed_records.reverse()
        return pd.DataFrame(all_computed_records), None


    fetch_start = start_date - timedelta(days=380)
    fetch_end = end_date + timedelta(days=2)
    df_d = yf.download(ticker, start=fetch_start.strftime('%Y-%m-%d'), end=fetch_end.strftime('%Y-%m-%d'), interval="1d", progress=False)
    if df_d.empty or len(df_d) < 35: return pd.DataFrame(), None
    if isinstance(df_d.columns, pd.MultiIndex): df_d.columns = df_d.columns.get_level_values(0)
    df_d = df_d.dropna()

    close, high, low = df_d['Close'], df_d['High'], df_d['Low']
    ma10 = close.rolling(10).mean()
    ma20 = close.rolling(20).mean()
    ema12, ema26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9, adjust=False).mean()
    hist = dif - dea

    low_min = low.rolling(window=9, min_periods=1).min()
    high_max = high.rolling(window=9, min_periods=1).max()
    rsv = (close - low_min) / (high_max - low_min) * 100
    k = rsv.ewm(com=2, adjust=False).mean()
    d = k.ewm(com=2, adjust=False).mean()

    is_buy_and_hold = is_short_bond_asset(ticker, name)
    trading_dates_forward = [d_dt for d_dt in df_d.index if d_dt.date() <= end_date]
    trading_dates_forward.sort()

    sim_holding = False
    all_computed_records = []

    for dt in trading_dates_forward:
        loc = df_d.index.get_loc(dt)
        if loc < 35: continue

        c_close, p_close = close.iloc[loc], close.iloc[loc - 1]
        c_ma10 = ma10.iloc[loc]
        c_ma20 = ma20.iloc[loc]
        p_ma20 = ma20.iloc[loc - 1]
        c_hist, p_hist = hist.iloc[loc], hist.iloc[loc - 1]
        c_dif, p_dif = dif.iloc[loc], dif.iloc[loc - 1]
        c_k, c_d = k.iloc[loc], d.iloc[loc]
        p_k, p_d = k.iloc[loc-1], d.iloc[loc-1]
        
        atr14 = (high.iloc[loc-13:loc+1] - low.iloc[loc-13:loc+1]).mean()
        atr_pct = (atr14 / c_close) * 100 if c_close > 0 else 0

        if is_buy_and_hold: stock_profile = "💰 短債長抱·收息池"
        else: stock_profile = f"🚀 動能({atr_pct:.1f}%)" if (atr_pct >= 3.5) else f"🏛️ 穩健({atr_pct:.1f}%)"

        change_pct = ((c_close - p_close) / p_close) * 100
        price_display = f"🔺 {c_close:.2f} (+{change_pct:.2f}%)" if change_pct > 0 else f"🔻 {c_close:.2f} ({change_pct:.2f}%)" if change_pct < 0 else f"➖ {c_close:.2f} (0.00%)"
        date_str, date_short = dt.strftime('%Y/%m/%d'), dt.strftime('%m/%d')
        
        actions = []
        if p_hist <= 0 and c_hist > 0: actions.append(f"日MACD剛金叉 ({date_short})")
        elif p_hist >= 0 and c_hist < 0: actions.append(f"日MACD剛死叉 ({date_short})")
        elif p_k <= p_d and c_k > c_d: actions.append(f"日KD剛金叉 ({date_short})")

        rec_text, detail_reason = evaluate_strategy_signal(
            c_close, p_close, c_ma10, c_ma20, p_ma20, c_hist, c_dif, p_dif, c_k, c_d, p_k, p_d, is_buy_and_hold, was_holding=sim_holding,
            ticker=ticker, p_hist=p_hist, atr_pct=atr_pct
        )

        if "買進" in rec_text or "續抱" in rec_text: sim_holding = True
        elif "賣出" in rec_text or "突破觀察" in rec_text: sim_holding = False

        if start_date <= dt.date() <= end_date:
            all_computed_records.append({"日期": date_str, "代碼": ticker, "名稱": name, "收盤價(漲跌)": price_display, "股性模式": stock_profile, "建議": rec_text, "最新動態": " / ".join(actions) if actions else "-", "詳細判定原因": detail_reason})

    all_computed_records.reverse()
    ma5_deduction_info = None
    if len(close) >= 5:
        curr_p, deduction_price = close.iloc[-1], close.iloc[-5]
        stand_on_ma5_price = close.iloc[-4:].sum() / 4.0
        ma5_deduction_info = {"current_price": curr_p, "deduction_price": deduction_price, "turn_up_price": deduction_price, "turn_up_diff_pct": ((deduction_price - curr_p) / curr_p) * 100 if curr_p > 0 else 0, "stand_on_ma5_price": stand_on_ma5_price, "stand_diff_pct": ((stand_on_ma5_price - curr_p) / curr_p) * 100 if curr_p > 0 else 0}
    return pd.DataFrame(all_computed_records), ma5_deduction_info

def generate_summary_insight(df_records, ticker, name, ma5_info=None):
    if df_records.empty: return ""
    latest_row = df_records.iloc[0]
    latest_date, latest_rec, latest_reason, latest_profile = latest_row['日期'], latest_row['建議'], latest_row['詳細判定原因'], latest_row['股性模式']
    
    if "單筆買回" in latest_rec: trend_status, box_color, border_color = "🎯 指數週線單筆買回訊號（次週一執行）", "#e8f5e9", "#2e7d32"
    elif "0050 試單買回" in latest_rec or "半倉續抱" in latest_rec: trend_status, box_color, border_color = "🟡 0050 分批試單 50%（待週OSC翻紅補滿）", "#fff9c4", "#fbc02d"
    elif "買進" in latest_rec and "醞釀" not in latest_rec: trend_status, box_color, border_color = "🟢 多頭啟動（買進建倉）", "#e8f5e9", "#81c784"
    elif "醞釀買進" in latest_rec: trend_status, box_color, border_color = "💡 醞釀轉強（準備試單）", "#e8f5e9", "#81c784"
    elif "續抱" in latest_rec: trend_status, box_color, border_color = "🟢 多頭趨勢（持股續抱）", "#e8f5e9", "#81c784"
    elif "賣出" in latest_rec: trend_status, box_color, border_color = "🔴 空頭趨勢（停利/停損出清）", "#ffebee", "#ef9a9a"
    elif "突破觀察" in latest_rec: trend_status, box_color, border_color = "🟡 防假突破（等待站穩）", "#fff9c4", "#fbc02d"
    elif "假金叉" in latest_rec or "假死叉" in latest_rec or "假跌破" in latest_rec: trend_status, box_color, border_color = "🛡️ 趨勢防禦（洗盤防護中）", "#fff3e0", "#ffb74d"
    else: trend_status, box_color, border_color = "⚪ 空頭架構（空手等待）", "#f5f5f5", "#e0e0e0"

    return "".join([
        f'<div style="background-color: {box_color}; border: 1.5px solid {border_color}; border-radius: 8px; padding: 16px 20px; margin-top: 20px;">',
        f'<h4 style="margin: 0 0 10px 0; color: #1a1a1a; font-size: 18px;">💡 綜合判斷結論：{ticker} - {name}</h4>',
        f'<div style="margin: 6px 0; font-size: 15px; color: #222;"><b>【當前定調】</b>：<span style="font-weight: bold;">{trend_status}</span></div>',
        f'<div style="margin: 6px 0; font-size: 14px; color: #444;"><b>【最新狀態 ({latest_date})】</b>：<b>{latest_rec}</b> ｜ 股性：<b>{latest_profile}</b></div>',
        f'<div style="margin: 10px 0 0 0; font-size: 15px; font-weight: bold; color: #b71c1c;">🎯 實戰操作建議：{latest_reason}</div></div>'
    ])

def style_dataframe(df):
    def color_trend(val):
        if isinstance(val, str):
            if '🔺' in val: return 'color: #ff4b4b; font-weight: bold;'
            elif '🔻' in val: return 'color: #00c853; font-weight: bold;'
            elif '⚠️' in val: return 'color: #f57c00; font-weight: bold;'
        return ''
    def color_holding(val):
        if isinstance(val, str):
            if '庫存' in val and '非庫存' not in val: return 'color: #1565c0; font-weight: bold; background-color: #e3f2fd;'
            elif '非庫存' in val: return 'color: #616161;'
        return ''
    def color_rec(val):
        if isinstance(val, str):
            if '單筆買回' in val: return 'color: #ffffff; font-weight: bold; background-color: #2e7d32;'
            elif '0050 試單買回' in val or '半倉續抱' in val: return 'color: #b78103; font-weight: bold; background-color: #fff9c4;'
            elif '買進' in val and '醞釀' not in val: return 'color: #1b5e20; font-weight: bold; background-color: #a5d6a7;'
            elif '醞釀買進' in val: return 'color: #1b5e20; font-weight: bold; background-color: #c8e6c9;'
            elif '續抱' in val: return 'color: #1b5e20; font-weight: bold; background-color: #c8e6c9;'
            elif '賣出' in val: return 'color: #b71c1c; font-weight: bold; background-color: #ffcdd2;'
            elif '假死叉' in val or '假跌破' in val: return 'color: #1b5e20; font-weight: bold; background-color: #c8e6c9;'
            elif '假金叉' in val: return 'color: #e65100; font-weight: bold; background-color: #ffe0b2;'
            elif '突破觀察' in val: return 'color: #b78103; font-weight: bold; background-color: #fff9c4;'
            elif '長期持有' in val: return 'color: #0d47a1; font-weight: bold; background-color: #e3f2fd;'
            elif '空手' in val or '空頭觀望' in val: return 'color: #757575; font-weight: bold; background-color: #fafafa;'
        return ''
    res = df.style
    if hasattr(res, "map"):
        if '持倉狀態' in df.columns: res = res.map(color_holding, subset=['持倉狀態'])
        if '收盤價(漲跌)' in df.columns: res = res.map(color_trend, subset=['收盤價(漲跌)'])
        if '建議' in df.columns: res = res.map(color_rec, subset=['建議'])
    else:
        if '持倉狀態' in df.columns: res = res.applymap(color_holding, subset=['持倉狀態'])
        if '收盤價(漲跌)' in df.columns: res = res.applymap(color_trend, subset=['收盤價(漲跌)'])
        if '建議' in df.columns: res = res.applymap(color_rec, subset=['建議'])
    return res

# ==========================================
# 📊 三竹風格 黑底三區塊 圖表運算
# ==========================================
@st.cache_data(ttl=300)
def get_chart_data(ticker, interval, period):
    df = yf.download(ticker, period=period, interval=interval, progress=False)
    if df.empty: return None
    if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
    df = df.dropna()

    df['MA5'] = df['Close'].rolling(window=5).mean()
    df['MA10'] = df['Close'].rolling(window=10).mean()
    df['MA20'] = df['Close'].rolling(window=20).mean() 

    df['DIF'] = df['Close'].ewm(span=12, adjust=False).mean() - df['Close'].ewm(span=26, adjust=False).mean()
    df['DEA'] = df['DIF'].ewm(span=9, adjust=False).mean()
    df['MACD_Hist'] = df['DIF'] - df['DEA']

    low_min = df['Low'].rolling(window=9, min_periods=1).min()
    high_max = df['High'].rolling(window=9, min_periods=1).max()
    df['RSV'] = (df['Close'] - low_min) / (high_max - low_min) * 100
    df['K'] = df['RSV'].ewm(com=2, adjust=False).mean()
    df['D'] = df['K'].ewm(com=2, adjust=False).mean()

    return df

# ==========================================
# 🧪 0050 週線三方案歷史回測引擎 (2020~2026)
# ==========================================
@st.cache_data(ttl=600)
def fetch_index_weekly_for_backtest(ticker, start_date, end_date):
    fetch_start = (start_date - timedelta(days=450)).strftime("%Y-%m-%d")
    fetch_end = (end_date + timedelta(days=7)).strftime("%Y-%m-%d")
    df = yf.download(ticker, start=fetch_start, end=fetch_end, interval="1wk", auto_adjust=True, progress=False)
    if df.empty or len(df) < 35:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna().copy()
    df["MA20"] = df["Close"].rolling(20).mean()
    df["DIF"] = df["Close"].ewm(span=12, adjust=False).mean() - df["Close"].ewm(span=26, adjust=False).mean()
    df["DEA"] = df["DIF"].ewm(span=9, adjust=False).mean()
    df["OSC"] = df["DIF"] - df["DEA"]
    return df

def run_0050_3ways_backtest(df, start_date, end_date, initial_capital=1_000_000, mode="opt1", buffer_pct=2.0):
    fee_rate = 0.001425
    tax_rate = 0.001
    idx_list = [i for i, d in enumerate(df.index) if start_date <= d.date() <= end_date and i >= 25]
    if not idx_list:
        return None

    first_i = idx_list[0]
    cash = 0.0
    shares = (initial_capital * (1 - fee_rate)) / df["Close"].iloc[first_i]
    pos_state = 1.0  # 0.0=空手, 0.5=半倉試單(建議三), 1.0=滿倉
    trades = []
    equity_curve = []

    for i in idx_list:
        dt = df.index[i]
        c_close = float(df["Close"].iloc[i])
        p_close = float(df["Close"].iloc[i - 1])
        c_open = float(df["Open"].iloc[i])
        c_ma20 = float(df["MA20"].iloc[i])
        p_ma20 = float(df["MA20"].iloc[i - 1])
        c_osc = float(df["OSC"].iloc[i])
        p_osc = float(df["OSC"].iloc[i - 1])

        if mode != "buy_hold" and i > first_i:
            is_below_ma20 = c_close < c_ma20
            is_osc_neg = c_osc < 0
            is_deep_break = c_close < (c_ma20 * (1.0 - buffer_pct / 100.0))
            was_prev_broken = (p_close < p_ma20) and (p_osc < 0)
            sell_signal = is_below_ma20 and is_osc_neg and (is_deep_break or was_prev_broken)

            is_above_ma20 = c_close > c_ma20
            is_red_k = c_close >= c_open
            is_osc_pos = c_osc > 0
            is_osc_turn_pos = (p_osc <= 0) and (c_osc > 0)
            is_osc_strengthen = c_osc > p_osc

            if pos_state > 0 and sell_signal:
                proceeds = shares * c_close * (1 - fee_rate - tax_rate)
                cash += proceeds
                shares = 0.0
                pos_state = 0.0
                reason = f"深破{buffer_pct:.0f}%" if is_deep_break else "連2週收破"
                trades.append({"日期": dt.strftime("%Y/%m/%d"), "動作": "🔴 賣出(100%)", "還原價位": round(c_close, 2), "備註": reason})

            elif pos_state < 1.0:
                if mode == "opt1":
                    if is_above_ma20 and is_osc_pos:
                        shares += (cash * (1 - fee_rate)) / c_close
                        cash = 0.0
                        pos_state = 1.0
                        trades.append({"日期": dt.strftime("%Y/%m/%d"), "動作": "🟢 買回(100%)", "還原價位": round(c_close, 2), "備註": "週OSC>0且站上20MA"})
                elif mode == "opt2":
                    is_strong_break = c_close > (c_ma20 * (1.0 + buffer_pct / 100.0))
                    was_prev_above = p_close > p_ma20
                    momentum_ok = is_osc_turn_pos or (is_red_k and (is_osc_pos or is_osc_strengthen))
                    if is_above_ma20 and momentum_ok and (is_strong_break or was_prev_above):
                        shares += (cash * (1 - fee_rate)) / c_close
                        cash = 0.0
                        pos_state = 1.0
                        reason = f"站上>{buffer_pct:.0f}%" if is_strong_break else "連2週站上"
                        trades.append({"日期": dt.strftime("%Y/%m/%d"), "動作": "🟢 買回(100%)", "還原價位": round(c_close, 2), "備註": reason})
                elif mode == "opt3":
                    if is_above_ma20 and is_osc_pos:
                        shares += (cash * (1 - fee_rate)) / c_close
                        cash = 0.0
                        label = "🟢 補滿(50%)" if pos_state == 0.5 else "🟢 買回(100%)"
                        pos_state = 1.0
                        trades.append({"日期": dt.strftime("%Y/%m/%d"), "動作": label, "還原價位": round(c_close, 2), "備註": "週OSC>0確認"})
                    elif pos_state == 0.0 and is_above_ma20 and is_red_k and is_osc_strengthen:
                        buy_cash = cash * 0.5
                        shares += (buy_cash * (1 - fee_rate)) / c_close
                        cash -= buy_cash
                        pos_state = 0.5
                        trades.append({"日期": dt.strftime("%Y/%m/%d"), "動作": "🟡 試單(50%)", "還原價位": round(c_close, 2), "備註": "紅K站上20MA+OSC轉強"})

        total_equity = cash + shares * c_close
        equity_curve.append((dt, total_equity))

    eq_series = pd.Series([v for _, v in equity_curve], index=[d for d, _ in equity_curve])
    final_val = float(eq_series.iloc[-1])
    total_ret = (final_val / initial_capital - 1) * 100
    days = max(1, (eq_series.index[-1] - eq_series.index[0]).days)
    years = days / 365.25
    cagr = ((final_val / initial_capital) ** (1 / years) - 1) * 100 if years > 0 else 0.0
    rolling_max = eq_series.cummax()
    mdd = float(((eq_series - rolling_max) / rolling_max).min() * 100)

    return {
        "final_val": final_val,
        "total_ret": total_ret,
        "cagr": cagr,
        "mdd": mdd,
        "trade_count": len(trades),
        "trades": trades,
        "equity_curve": eq_series
    }

# ==========================================
# 🎯 頁面分頁宣告 (最先宣告，保證正常渲染)
# ==========================================
tab_dashboard, tab_rules, tab_settings, tab_war_room, tab_deep_dive, tab_0050_bt = st.tabs(["📊 看盤儀表板", "📖 策略判斷原則", "⚙️ 自選股編輯", "⚔️ 買賣戰情室", "🔬 深度分析", "🧪 指數週線回測"])

INVENTORY_WATCHLIST = parse_watchlist(st.session_state.watchlist_inventory_text)
INVENTORY_TICKERS = tuple(sorted(INVENTORY_WATCHLIST.keys()))

if st.session_state.current_group_choice == "庫存": ACTIVE_WATCHLIST = INVENTORY_WATCHLIST
elif st.session_state.current_group_choice == "自選股 2": ACTIVE_WATCHLIST = parse_watchlist(st.session_state.watchlist_2_text)
elif st.session_state.current_group_choice == "自選股 3": ACTIVE_WATCHLIST = parse_watchlist(st.session_state.watchlist_3_text)
else: ACTIVE_WATCHLIST = parse_watchlist(st.session_state.watchlist_1_text)

display_df = analyze_signals_comprehensive(
    ACTIVE_WATCHLIST,
    inventory_tickers=INVENTORY_TICKERS
)
market_trend_global = get_market_trend(st.session_state.market_ticker_input)
check_and_notify_signals(display_df, market_trend_global, st.session_state.current_group_choice)

with tab_dashboard:
    col_group, col_empty = st.columns([1, 1])
    with col_group:
        group_options = ["自選股 1", "自選股 2", "自選股 3", "庫存"]
        curr_grp_idx = group_options.index(st.session_state.current_group_choice) if st.session_state.current_group_choice in group_options else 0
        current_group = st.radio("📌 選擇自選股組合：", group_options, index=curr_grp_idx, horizontal=True)
        if current_group != st.session_state.current_group_choice:
            st.session_state.current_group_choice = current_group
            save_settings()
            st.rerun()

    st.divider()
    col_temp1, col_temp2, col_temp3 = st.columns([2, 2, 2])
    with col_temp1: st.text_input("輸入代碼 (例：2317.TW)", key="search_ticker", on_change=update_selected_from_search)
    with col_temp2: st.text_input("輸入名稱 (選填)", key="search_name", on_change=update_other_inputs)
    if temp_ticker:
        tmp_t, tmp_n = temp_ticker, temp_name
        temp_df = analyze_signals_comprehensive(
            {tmp_t: tmp_n if tmp_n else tmp_t},
            inventory_tickers=INVENTORY_TICKERS
        )
        if not temp_df.empty and "⚠️ 無資料" not in temp_df.iloc[0]['收盤價(漲跌)']:
            st.dataframe(style_dataframe(temp_df.drop(columns=['股性類別'])), use_container_width=True)
            with col_temp3:
                st.write("")
                st.write("")
                if st.button(f"➕ 加入到當前【{st.session_state.current_group_choice}】"):
                    if st.session_state.current_group_choice == "庫存": target_key = "watchlist_inventory_text"
                    elif st.session_state.current_group_choice == "自選股 2": target_key = "watchlist_2_text"
                    elif st.session_state.current_group_choice == "自選股 3": target_key = "watchlist_3_text"
                    else: target_key = "watchlist_1_text"
                    if tmp_t not in st.session_state[target_key]:
                        st.session_state[target_key] += f"\n{tmp_t},{tmp_n if tmp_n else tmp_t}"
                        save_settings()
                        st.rerun()
                    else: st.warning("此標的已在清單中。")
        else: st.error("無法取得該代碼資料。")
    st.divider()

    if not display_df.empty:
        st.subheader(f"📊 【{st.session_state.current_group_choice}】狀態總覽")
        filter_opt = st.radio("🔍 狀態篩選：", ["👀 顯示全部", "🟢 買進建倉(含預警)", "🟢 波段續抱", "🔵 長期持有", "🔴 賣出(空頭成型)", "⚠️ 假金叉/死叉防禦", "⚪ 空手觀望", "⚡ 剛發生交叉"], index=0, horizontal=True)
        filtered_df = display_df.copy()
        if filter_opt == "🟢 買進建倉(含預警)": filtered_df = filtered_df[filtered_df['建議'].str.contains("買進|單筆買回|試單買回|補滿", na=False)]
        elif filter_opt == "🟢 波段續抱": filtered_df = filtered_df[filtered_df['建議'].str.contains("續抱", na=False)]
        elif filter_opt == "🔵 長期持有": filtered_df = filtered_df[filtered_df['建議'].str.contains("長期持有", na=False)]
        elif filter_opt == "🔴 賣出(空頭成型)": filtered_df = filtered_df[filtered_df['建議'].str.contains("賣出", na=False)]
        elif filter_opt == "⚠️ 假金叉/死叉防禦": filtered_df = filtered_df[filtered_df['建議'].str.contains("假金叉|假死叉|假跌破|突破觀察", na=False)]
        elif filter_opt == "⚪ 空手觀望": filtered_df = filtered_df[filtered_df['建議'].str.contains("空手|空頭觀望", na=False)]
        elif filter_opt == "⚡ 剛發生交叉": filtered_df = filtered_df[filtered_df['最新動態'] != "-"]

        if filtered_df.empty: st.info("無符合標的。")
        else:
            df_inv = filtered_df[filtered_df['持倉狀態'] == "📦 庫存"].reset_index(drop=True)
            df_non_inv = filtered_df[filtered_df['持倉狀態'] == "👀 非庫存"].reset_index(drop=True)

            st.markdown(f"#### 📦 庫存持股建議（已持有：續抱 / 賣出 / 短債收息）({len(df_inv)} 檔)")
            if df_inv.empty:
                st.info("此組合中目前無符合條件的庫存標的（可至『⚙️ 自選股編輯 → 📦 庫存』維護持股清單）。")
            else:
                ev_inv = st.dataframe(
                    style_dataframe(df_inv.drop(columns=['股性類別'])),
                    use_container_width=True, on_select="rerun", selection_mode="single-row", key="table_inv",
                    column_config={"Yahoo股市": st.column_config.LinkColumn("🔗 Yahoo股市", display_text="點擊前往")}
                )
                if ev_inv.selection.rows:
                    st.session_state.selected_ticker = df_inv.iloc[ev_inv.selection.rows[0]]['代碼']

            if st.session_state.current_group_choice != "庫存":
                st.write("")
                st.markdown(f"#### 👀 非庫存觀察建議（空手：買進 / 醞釀 / 觀望）({len(df_non_inv)} 檔)")
                if df_non_inv.empty:
                    st.info("目前無符合條件的非庫存標的。")
                else:
                    ev_non_inv = st.dataframe(
                        style_dataframe(df_non_inv.drop(columns=['股性類別'])),
                        use_container_width=True, on_select="rerun", selection_mode="single-row", key="table_non_inv",
                        column_config={"Yahoo股市": st.column_config.LinkColumn("🔗 Yahoo股市", display_text="點擊前往")}
                    )
                    if ev_non_inv.selection.rows:
                        st.session_state.selected_ticker = df_non_inv.iloc[ev_non_inv.selection.rows[0]]['代碼']

    st.divider()
    col_title, col_toggle = st.columns([3, 2])
    with col_toggle: chart_timeframe = st.radio("📊 線圖顯示週期：", ["日線圖 (Daily)", "週線圖 (Weekly)"], index=0, horizontal=True)
    with col_title: st.subheader(f"📉 價量與指標複合分析圖 ({chart_timeframe})")

    tf_interval = "1wk" if chart_timeframe == "週線圖 (Weekly)" else "1d"
    tf_period = "2y" if chart_timeframe == "週線圖 (Weekly)" else "1y"

    options = [f"{k} - {v}" for k, v in ACTIVE_WATCHLIST.items()]
    if options:
        default_idx = 0
        if st.session_state.selected_ticker:
            for i, opt in enumerate(options):
                if opt.startswith(st.session_state.selected_ticker):
                    default_idx = i
                    break
        selected_option = st.selectbox("請選擇要查看的標的：", options, index=default_idx)
        selected_ticker = selected_option.split(" - ")[0]
        st.session_state.selected_ticker = selected_ticker

        with st.spinner("繪製圖表中..."):
            chart_df = get_chart_data(selected_ticker, tf_interval, tf_period)
            
            if chart_df is not None:
                fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.02, row_heights=[0.55, 0.2, 0.25])

                fig.add_trace(go.Candlestick(x=chart_df.index, open=chart_df['Open'], high=chart_df['High'], low=chart_df['Low'], close=chart_df['Close'], name='K線', increasing_line_color='#FF0000', increasing_fillcolor='#FF0000', decreasing_line_color='#00FF00', decreasing_fillcolor='#00FF00'), row=1, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['MA5'], line=dict(color='#FFFF00', width=1.5), name='5T'), row=1, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['MA10'], line=dict(color='#00FFFF', width=1.5), name='10T'), row=1, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['MA20'], line=dict(color='#FF00FF', width=1.5), name='20T'), row=1, col=1)

                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['K'], line=dict(color='#FFFF00', width=1.2), name='9K'), row=2, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['D'], line=dict(color='#00FFFF', width=1.2), name='9D'), row=2, col=1)

                macd_colors = ['#FF0000' if val > 0 else '#00FF00' for val in chart_df['MACD_Hist']]
                fig.add_trace(go.Bar(x=chart_df.index, y=chart_df['MACD_Hist'], marker_color=macd_colors, name='MACD柱'), row=3, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['DIF'], line=dict(color='#FFFF00', width=1.2), name='DIF12-26'), row=3, col=1)
                fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['DEA'], line=dict(color='#00FFFF', width=1.2), name='MACD9'), row=3, col=1)
                fig.add_hline(y=0, line_color='white', line_width=0.5, line_dash="dash", row=3, col=1)

                chart_dates = chart_df.index.strftime('%Y-%m-%d').tolist()
                dt_all = pd.date_range(start=chart_df.index[0], end=chart_df.index[-1])
                dt_breaks = [d.strftime('%Y-%m-%d') for d in dt_all if d.strftime('%Y-%m-%d') not in chart_dates]
                end_date_c = chart_df.index[-1]
                start_date_c = end_date_c - pd.DateOffset(years=1) if tf_interval == "1wk" else end_date_c - pd.DateOffset(months=3)

                fig.update_layout(
                    plot_bgcolor='#000000', paper_bgcolor='#000000', font=dict(color='#FFFFFF'),
                    height=750, margin=dict(l=10, r=40, t=10, b=30), xaxis_rangeslider_visible=False,
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="white", size=11)), hovermode="x unified"
                )
                fig.update_xaxes(showgrid=True, gridcolor='#333333', gridwidth=0.5, zeroline=False, range=[start_date_c, end_date_c], rangebreaks=[dict(values=dt_breaks)], row=3, col=1)
                fig.update_yaxes(showgrid=True, gridcolor='#333333', gridwidth=0.5, side='right', zeroline=False)
                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
            else: st.warning("⚠️ 無法取得該標的的 K 線圖資料。")

with tab_rules:
    st.header("📖 雙指標波段系統 - 三層分流架構與策略原則")
    st.markdown("""
    本系統依據標的風險屬性，自動執行 **「第一層：指數週線／第二層：個股日線／第三層：短債長抱」** 三層分流管理：

    | 分層架構 | 適用標的 | 運作週期 | 核心策略 |
    | :--- | :--- | :---: | :--- |
    | **🏛️ 第一層：指數週線** | `0050.TW`、`006208.TW`、`VOO`、`SPY`、`IVV`（緩衝 2%）；`QQQM`、`QQQ`（緩衝 3%） | **週線 (Weekly)** | 買賣雙端對稱濾網（深破/站上緩衝% 或 連2週確認） |
    | **📈 第二層：個股日線** | 台股、港股個別股票與其他非核心標的 | **日線 (Daily)** | 日 MACD + 20MA/10MA + KD 提前預警 + DIF 15% 衰退停利 |
    | **💰 第三層：短債長抱** | `SGOV`、`BIL`、`SHV`、`00719B.TW`（0-3年美債） | **免出場** | 現金停泊與純收息池，不受均線與 MACD 干擾 |

    ---

    ### 🧭 詳細交易法則
    
    1. **💡 提前佈局法則 (KD 金叉預警＋10MA 底部試單保護)**
       * **觸發條件**：MACD 仍未金叉，但 **KD 於低檔發生黃金交叉，且股價站上 10MA**。
       * **動作**：提早 1~2 天啟動「小量買進試單」；進場後只要 **守穩 10MA 且當日收紅或 DIF 向上**，即維持「🟢 震盪續抱 (底部試單守10MA)」挑戰月線，直到跌破 10MA 才觸發停損。
    2. **🟢 買進 / 續抱法則（收紅＋緩衝濾網）**
       * **觸發條件**：日 MACD 紅柱、連續 2 日站上日 20MA (月線)，**且當日須收紅/平盤**，並滿足 **「站上月線 ≥ 1%」或「月線上彎」**（保留水下反彈進場彈性，但排除黑 K 貼線弱勢買點）。
       * **動作**：多頭趨勢確立，果斷買進或安心續抱。
    3. **🔴 賣出 / 出清法則（ATR% 動態緩衝＋連 2 日破線）**
       * **動態緩衝**：穩健股（ATR < 3.5%）月線緩衝 **2%**；高動能股（ATR ≥ 3.5%）月線緩衝放寬至 **0.5 × ATR%（上限 4%）**。
       * **觸發條件**：① 日 MACD 翻綠死叉且破線；② 日 MACD 仍紅柱但 **單日深破 20MA 超過動態緩衝**；③ **連續 2 日收破 20MA**。若 MACD 仍紅柱且僅於緩衝內微幅破線第 1 日，則列為「🛡️ 震盪續抱 (破月線第1日觀察)」，避免被洗盤雙巴。
    4. **⚠️ 假金叉排除濾網 (空方逃命波防禦)**
       * **觸發條件**：日 MACD 柱狀雖翻紅，**但股價被壓在 20MA (月線) 之下**。
       * **動作**：此為空頭排列下的弱勢反彈，維持空手觀望，堅決不接刀！
    5. **🛡️ 假死叉防禦濾網 (高檔洗盤防禦)**
       * **觸發條件**：日 MACD 柱狀雖微幅翻綠，**但當天為上漲/平盤，或股價未實質跌破 10MA**。
       * **動作**：此為高檔強勢震盪洗盤，忽略死叉訊號，堅定抱牢不被洗下車！
    6. **🔴 提前停利濾網 (DIF 反轉向下衰退達 15%)**
       * **觸發條件**：波段續抱中，但當日 DIF 小於前一日 DIF 的 85% (衰退達 15%)。
       * **動作**：動能顯著衰退，強制賣出提前停利。
    7. **🟡 單日假突破過濾 (2日確認法)**
       * **觸發條件**：雖然 MACD 翻紅且今日站上月線，但昨日收盤價卻在月線之下。
       * **動作**：避免單日誘多陷阱，需等待明日收盤再次確認，今日判定為「突破觀察」暫不買進。
    8. **🏛️ 第一層：核心指數 ETF 週線對稱策略（0050 / VOO / QQQM，每週五定盤判讀）**
       * **🟢 多頭續抱區**：週 K `收盤價 > 週20MA` 且 `週OSC > 0` → 安心續抱（定期定額不停扣）。
       * **🛡️ 假跌破 / 洗盤**：只符合其中一項（`收盤價 > 週20MA 且 週OSC < 0` 或 `收盤價 < 週20MA 且 週OSC > 0`）→ 不動如山，忽略雜訊不賣出。
       * **🔴 賣出訊號（AND 雙重確認＋雙層防雙巴）**：週 K `收盤價 < 週20MA` **且** `週OSC < 0`，並滿足 **「跌破週20MA 超過 2%」** 或 **「連續 2 週收破確認」** → 次週一賣出變現至現金池（定期定額不停扣）；若僅微幅跌破 ≤ 2% 且為第 1 週，則先列為假跌破緩衝觀察，避免隔週雙巴。
       * **⚪ 空頭觀望區**：現金池待機中，週 K `收盤價 < 週20MA` 且 `週OSC < 0` → 維持現金池待機，靠定期定額低檔累積。
       * **🎯 單筆買回訊號（建議二：對稱 2% 或連 2 週濾網）**：現金池待機中，週 K 站上 `週20MA` 且動能轉正／轉強，並滿足 **「強勢站上週20MA 超過 2%」** 或 **「連續 2 週收在週20MA 之上」** → 次週一將現金池 **100%** 單筆買回 0050；若僅微幅站上 ≤ 2% 且為第 1 週，則先列為「🟡 突破觀察」，過濾貼線假反彈。
    9. **📦 庫存 & 👀 非庫存分流建議**
       * **📦 庫存（已持有）**：凡列入『⚙️ 自選股編輯 → 📦 庫存』的標的，系統一律以持股視角判斷，只給出 **波段續抱 / 震盪續抱 / 賣出 / 0050加碼** 等持股管理指令。
       * **👀 非庫存（空手）**：未在庫存清單中的標的，系統一律以空手視角判斷，只給出 **買進 / 醞釀買進 / 突破觀察 / 假金叉排除 / 空手觀望** 等進場篩選指令，避免對未持股發出賣出雜訊。
    """)

with tab_settings:
    st.subheader("⚙️ 編輯自選股清單（含庫存持股管理）")
    edit_tab_inv, edit_tab1, edit_tab2, edit_tab3 = st.tabs(["📦 庫存 (實際持股)", "📁 自選股 1 (標準預設)", "📁 自選股 2", "📁 自選股 3"])
    with edit_tab_inv:
        st.caption("💡 凡列入此「庫存」清單的標的，系統在所有組合與戰情室中皆會自動以【📦 庫存】身份給予「續抱 / 賣出」建議；未列入者則以【👀 非庫存】身份給予「買進 / 醞釀 / 觀望」建議。")
        u_input_inv = st.text_area("📦 編輯庫存持股清單 (格式：代碼,名稱)：", st.session_state.watchlist_inventory_text, height=300, key="text_edit_inv")
        if u_input_inv != st.session_state.watchlist_inventory_text: st.session_state.watchlist_inventory_text = u_input_inv; save_settings()
    with edit_tab1:
        u_input1 = st.text_area("📝 編輯自選股 1 清單：", st.session_state.watchlist_1_text, height=300, key="text_edit_1")
        if u_input1 != st.session_state.watchlist_1_text: st.session_state.watchlist_1_text = u_input1; save_settings()
    with edit_tab2:
        u_input2 = st.text_area("📝 編輯自選股 2 清單：", st.session_state.watchlist_2_text, height=300, key="text_edit_2")
        if u_input2 != st.session_state.watchlist_2_text: st.session_state.watchlist_2_text = u_input2; save_settings()
    with edit_tab3:
        u_input3 = st.text_area("📝 編輯自選股 3 清單：", st.session_state.watchlist_3_text, height=300, key="text_edit_3")
        if u_input3 != st.session_state.watchlist_3_text: st.session_state.watchlist_3_text = u_input3; save_settings()

    st.divider()
    st.subheader("🏛️ 三層分流架構設定總覽（自動分流）")
    st.info(
        "📌 **第一層【指數週線】**：`0050.TW`、`006208.TW`、`VOO`、`SPY`、`IVV`（±2% / 連2週對稱濾網），`QQQM`、`QQQ`（±3% / 連2週對稱濾網）。列在上方『📦 庫存』即監控賣出／續抱，移出庫存即自動切換監控『🎯 單筆買回』！\n\n"
        "📈 **第二層【個股日線】**：其餘台股與港股皆採日線 MACD + 20MA/10MA + KD 預警 + DIF 15% 衰退停利。\n\n"
        "💰 **第三層【短債長抱】**：`SGOV`、`BIL`、`SHV`、`00719B.TW` 維持免出場純收息現金停泊池。"
    )

    st.divider()
    st.subheader("🔔 LINE 即時通知與定時早晚報設定（已設為常開）")
    col_l1, col_l2 = st.columns([1, 1])
    with col_l1:
        st.checkbox("啟用【盤中關鍵訊號即時推播】", value=st.session_state.enable_line_notify_input, key="enable_line_notify_input", on_change=update_other_inputs)
        st.checkbox("啟用【每日定時早晚報推播】", value=st.session_state.enable_daily_reports_input, key="enable_daily_reports_input", on_change=update_other_inputs)
        line_token = st.text_input("Channel Access Token (Long-lived)：", type="password", value=st.session_state.line_token_input, key="line_token_input", on_change=update_other_inputs)
        line_user_id = st.text_input("Your User ID：", value=st.session_state.line_user_id_input, key="line_user_id_input", on_change=update_other_inputs)
    with col_l2:
        st.markdown("#### 🧪 手動測試推播功能")
        c_btn1, c_btn2, c_btn3 = st.columns(3)
        with c_btn1:
            if st.button("連線測試"):
                if not line_token or not line_user_id: st.error("請先填入 Token 與 User ID！")
                else:
                    ok, res = send_line_message(line_token, line_user_id, f"🔔【雙指標系統】連線測試成功！當前時間：{get_tw_now().strftime('%Y-%m-%d %H:%M:%S')}。")
                    if ok: st.success("✅ 連線成功！")
                    else: st.error(f"❌ 失敗：{res}")
        with c_btn2:
            if st.button("發送盤前早報"):
                if not line_token or not line_user_id: st.error("請先填入 Token 與 User ID！")
                else:
                    ok, res = send_line_message(line_token, line_user_id, build_morning_report(display_df, market_trend_global, st.session_state.current_group_choice))
                    if ok: st.success("✅ 早報推播成功！")
                    else: st.error(f"❌ 失敗：{res}")
        with c_btn3:
            if st.button("發送盤後晚報"):
                if not line_token or not line_user_id: st.error("請先填入 Token 與 User ID！")
                else:
                    ok, res = send_line_message(line_token, line_user_id, build_evening_report(display_df, st.session_state.current_group_choice))
                    if ok: st.success("✅ 晚報推播成功！")
                    else: st.error(f"❌ 失敗：{res}")

with tab_war_room:
    st.subheader(f"⚔️ 買賣戰情室【{st.session_state.current_group_choice}】 (MACD 搭配雙向濾網版)")
    if display_df.empty: st.warning(f"⚠️【{st.session_state.current_group_choice}】目前為空。")
    else:
        today_str, grp_name_clean = get_tw_now().strftime('%Y%m%d'), st.session_state.current_group_choice.replace(" ", "")
        def render_section_with_export(title_text, df_sec, key_prefix):
            col_t, col_b = st.columns([4, 1])
            with col_t: st.markdown(f"#### {title_text}")
            with col_b:
                if not df_sec.empty: st.download_button("📥 匯出當日報表", df_sec.to_csv(index=False).encode('utf-8-sig'), f"戰情室_{key_prefix}_{grp_name_clean}_{today_str}.csv", "text/csv", key=f"btn_exp_{key_prefix}")

        df_inv_all = display_df[display_df['持倉狀態'] == "📦 庫存"].reset_index(drop=True)
        df_non_inv_all = display_df[display_df['持倉狀態'] == "👀 非庫存"].reset_index(drop=True)

        # ==================== 區塊一：📦 庫存建議 ====================
        st.markdown(f"### 📦 庫存持股建議（共 {len(df_inv_all)} 檔）")
        if df_inv_all.empty:
            st.info("當前組合無庫存持股標的。")
        else:
            df_inv_sell = df_inv_all[df_inv_all['建議'].str.contains("賣出", na=False)].reset_index(drop=True)
            df_inv_add = df_inv_all[df_inv_all['建議'].str.contains("單筆買回|補滿", na=False)].reset_index(drop=True)
            df_inv_hold = df_inv_all[df_inv_all['建議'].str.contains("波段續抱|震盪續抱|多頭續抱|半倉續抱|假跌破|長期持有", na=False)].reset_index(drop=True)

            if not df_inv_sell.empty:
                render_section_with_export(f"🔴 庫存出場警報（死叉 / 破線 / DIF反轉）：賣出停利停損 ({len(df_inv_sell)})", df_inv_sell, "庫存賣出")
                st.dataframe(style_dataframe(df_inv_sell.drop(columns=['股性類別'])), use_container_width=True)
            if not df_inv_add.empty:
                render_section_with_export(f"🎯 指數週線單筆買回：加碼機會 ({len(df_inv_add)})", df_inv_add, "庫存加碼")
                st.dataframe(style_dataframe(df_inv_add.drop(columns=['股性類別'])), use_container_width=True)
            if not df_inv_hold.empty:
                render_section_with_export(f"🟢 庫存安全續抱（多頭續抱 / 假死叉防禦 / 核心被動）：安心續抱 ({len(df_inv_hold)})", df_inv_hold, "庫存續抱")
                st.dataframe(style_dataframe(df_inv_hold.drop(columns=['股性類別'])), use_container_width=True)

        # ==================== 區塊二：👀 非庫存建議 ====================
        if st.session_state.current_group_choice != "庫存":
            st.divider()
            st.markdown(f"### 👀 非庫存觀察建議（共 {len(df_non_inv_all)} 檔）")
            if df_non_inv_all.empty:
                st.info("當前組合無非庫存標的。")
            else:
                df_non_buy = df_non_inv_all[df_non_inv_all['建議'].str.contains("買進|單筆買回|試單買回", na=False)].reset_index(drop=True)
                df_non_fake = df_non_inv_all[df_non_inv_all['建議'].str.contains("假金叉排除|突破觀察|假跌破", na=False)].reset_index(drop=True)
                df_non_empty = df_non_inv_all[df_non_inv_all['建議'].str.contains("空頭格局|空頭觀望|長期持有", na=False)].reset_index(drop=True)

                if not df_non_buy.empty:
                    render_section_with_export(f"🚀 非庫存買進機會（個股金叉 / KD預警 / 指數週線買回）：進場建倉 ({len(df_non_buy)})", df_non_buy, "非庫存買進")
                    st.dataframe(style_dataframe(df_non_buy.drop(columns=['股性類別'])), use_container_width=True)
                if not df_non_fake.empty:
                    render_section_with_export(f"⚠️ 洗盤陷阱防禦（假金叉排除 / 單日假突破觀察）：暫不追高 ({len(df_non_fake)})", df_non_fake, "非庫存假訊號")
                    st.dataframe(style_dataframe(df_non_fake.drop(columns=['股性類別'])), use_container_width=True)
                if not df_non_empty.empty:
                    render_section_with_export(f"⚪ 空手等待區（空頭格局 / 核心被動觀察）：耐心等待 ({len(df_non_empty)})", df_non_empty, "非庫存觀望")
                    st.dataframe(style_dataframe(df_non_empty.drop(columns=['股性類別'])), use_container_width=True)

with tab_deep_dive:
    st.subheader("🔬 個股走勢深度分析")
    col_stock, col_start, col_end = st.columns([2, 2, 2])
    deep_options_dict = ACTIVE_WATCHLIST.copy()
    if temp_ticker and temp_ticker not in deep_options_dict: deep_options_dict[temp_ticker] = temp_name if temp_name else temp_ticker
    deep_options = [f"{k} - {v}" for k, v in deep_options_dict.items()]

    with col_stock:
        default_deep_idx = 0
        if st.session_state.selected_ticker:
            for i, opt in enumerate(deep_options):
                if opt.startswith(st.session_state.selected_ticker): default_deep_idx = i; break
        selected_deep_opt = st.selectbox("📌 選擇要分析的標的：", deep_options, index=default_deep_idx, key="deep_stock_select")
        target_ticker = selected_deep_opt.split(" - ")[0] if selected_deep_opt else None
        target_name = deep_options_dict.get(target_ticker, target_ticker)

    now_tw_date = get_tw_now().date()
    with col_start: start_date = st.date_input("📅 起始時間：", value=now_tw_date - timedelta(days=60), key="deep_start_date")
    with col_end: end_date = st.date_input("📅 結束時間：", value=now_tw_date, key="deep_end_date")

    if start_date > end_date: st.error("⚠️ 起始時間必須早於或等於結束時間。")
    elif target_ticker:
        with st.spinner(f"正在逐日回溯 {target_ticker}..."):
            hist_signals_df, ma5_info = generate_historical_signals_table(
                target_ticker, target_name, start_date, end_date
            )
        if hist_signals_df.empty: st.warning("⚠️ 區間內無資料。")
        else:
            col_dh_title, col_dh_btn = st.columns([4, 1])
            with col_dh_title: st.markdown(f"#### 📋 {target_ticker} - {target_name} 逐日狀態明細表")
            with col_dh_btn: st.download_button("📥 匯出當日報表", hist_signals_df.to_csv(index=False).encode('utf-8-sig'), f"深度分析_{target_ticker}_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}.csv", "text/csv", key="btn_exp_deep_table")
            st.dataframe(style_dataframe(hist_signals_df), use_container_width=True, hide_index=True)
            st.markdown(generate_summary_insight(hist_signals_df, target_ticker, target_name, ma5_info), unsafe_allow_html=True)

with tab_0050_bt:
    st.subheader("🧪 核心指數 ETF 週線三方案 2020～2026 歷史回測比較")
    col_bt0, col_bt1, col_bt2, col_bt3 = st.columns([1.2, 1, 1, 1])
    with col_bt0:
        bt_ticker = st.selectbox("📌 選擇回測指數 ETF：", ["0050.TW", "VOO", "QQQM", "006208.TW"], index=0, key="bt_index_ticker")
    bt_buf = INDEX_WEEKLY_BUFFER_MAP.get(bt_ticker, 2.0)
    st.caption(f"💡 賣出規則（三方案共通）：週K < 週20MA 且 週OSC < 0，並滿足「深破 {bt_buf:.0f}%」或「連續 2 週收破」；皆使用還原權息價格並計入手續費 (0.1425%) 與證交稅 (0.1%)。")

    with col_bt1:
        bt_start = st.date_input("📅 回測起始日：", value=datetime(2020, 1, 1).date(), key="bt_0050_start")
    with col_bt2:
        bt_end = st.date_input("📅 回測結束日：", value=get_tw_now().date(), key="bt_0050_end")
    with col_bt3:
        bt_capital = st.number_input("💰 初始投入資金：", min_value=100_000, max_value=100_000_000, value=1_000_000, step=100_000, key="bt_0050_cap")

    if bt_start >= bt_end:
        st.error("⚠️ 起始時間必須早於結束時間。")
    else:
        with st.spinner(f"正在載入 {bt_ticker} 週線還原歷史資料並計算三方案績效..."):
            df_bt_w = fetch_index_weekly_for_backtest(bt_ticker, bt_start, bt_end)

        if df_bt_w is None or df_bt_w.empty:
            st.warning(f"⚠️ 無法取得 {bt_ticker} 週線資料，請稍後再試。")
        else:
            strategies = [
                ("基準：單純買進持有 (Buy & Hold)", "buy_hold", "#90a4ae"),
                ("建議一：週OSC > 0 嚴格對稱買回", "opt1", "#2e7d32"),
                (f"建議二：站上{bt_buf:.0f}%或連2週對稱濾網 (實戰採用)", "opt2", "#1565c0"),
                ("建議三：分批買回 (50%試單+50%確認)", "opt3", "#ef6c00"),
            ]
            summary_rows = []
            bt_results = {}
            fig_bt = go.Figure()

            for label, mode, color in strategies:
                res = run_0050_3ways_backtest(df_bt_w, bt_start, bt_end, initial_capital=bt_capital, mode=mode, buffer_pct=bt_buf)
                if res:
                    bt_results[label] = res
                    summary_rows.append({
                        "策略方案": label,
                        "期末資產(萬)": round(res["final_val"] / 10000, 2),
                        "累積總報酬(%)": round(res["total_ret"], 2),
                        "年化報酬 CAGR(%)": round(res["cagr"], 2),
                        "最大回檔 MDD(%)": round(res["mdd"], 2),
                        "總進出次數": res["trade_count"],
                    })
                    fig_bt.add_trace(go.Scatter(
                        x=res["equity_curve"].index,
                        y=res["equity_curve"].values / 10000,
                        mode="lines",
                        name=label,
                        line=dict(color=color, width=2.5 if mode != "buy_hold" else 2, dash="dash" if mode == "buy_hold" else "solid")
                    ))

            if summary_rows:
                st.markdown("#### 📊 績效總表對照")
                df_summary = pd.DataFrame(summary_rows)
                st.dataframe(df_summary, use_container_width=True, hide_index=True)

                col_chart_h, col_chart_chk = st.columns([3, 2])
                with col_chart_h:
                    st.markdown("#### 📈 總資產成長曲線比較（單位：萬元）")
                with col_chart_chk:
                    show_bt_events = st.checkbox("📌 標註 2020～2026 重大市場事件", value=True, key="bt_show_events")

                if show_bt_events:
                    major_events = [
                        ("2020-03-19", "2020/03 疫情股災", "#d32f2f"),
                        ("2021-05-15", "2021/05 三級警戒", "#f57c00"),
                        ("2022-02-24", "2022/02 俄烏/暴力升息", "#d32f2f"),
                        ("2023-03-10", "2023/03 SVB倒閉", "#f57c00"),
                        ("2023-11-13", "2023/11 AI突破起漲", "#2e7d32"),
                        ("2024-08-05", "2024/08 日圓平倉重挫", "#d32f2f"),
                        ("2025-04-07", "2025/04 川普對等關稅", "#d32f2f"),
                        ("2025-06-18", "2025/06 0050 1拆4", "#1565c0"),
                        ("2026-09-17", "2026/09 Fed重啟升息", "#f57c00"),
                        ("2026-11-25", "2026/11 關稅+AI重挫", "#d32f2f"),
                    ]
                    visible_idx = 0
                    for ev_str, ev_label, ev_color in major_events:
                        ev_dt = datetime.strptime(ev_str, "%Y-%m-%d").date()
                        if bt_start <= ev_dt <= bt_end:
                            fig_bt.add_shape(
                                type="line",
                                x0=ev_str, x1=ev_str,
                                y0=0, y1=1,
                                yref="paper",
                                line=dict(color=ev_color, width=1.2, dash="dot")
                            )
                            y_pos = 0.99 if (visible_idx % 2 == 0) else 0.72
                            fig_bt.add_annotation(
                                x=ev_str,
                                y=y_pos,
                                yref="paper",
                                text=ev_label,
                                showarrow=False,
                                textangle=-90,
                                xanchor="left",
                                yanchor="top",
                                font=dict(size=10, color=ev_color),
                                bgcolor="rgba(255, 255, 255, 0.85)",
                                bordercolor=ev_color,
                                borderwidth=0.8
                            )
                            visible_idx += 1

                fig_bt.update_layout(
                    height=520,
                    margin=dict(l=10, r=20, t=25, b=20),
                    yaxis_title="資產總值 (萬元)",
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0)
                )
                st.plotly_chart(fig_bt, use_container_width=True)

                st.markdown("#### 📋 各方案歷史進出明細")
                for label, _, _ in strategies[1:]:
                    res = bt_results.get(label)
                    if res:
                        with st.expander(f"{label} — 共 {res['trade_count']} 筆進出（累積報酬 {res['total_ret']:.2f}% / MDD {res['mdd']:.2f}%）"):
                            if res["trades"]:
                                df_tr = pd.DataFrame(res["trades"])
                                st.dataframe(df_tr, use_container_width=True, hide_index=True)
                                st.download_button(
                                    "📥 匯出進出明細 CSV",
                                    df_tr.to_csv(index=False).encode("utf-8-sig"),
                                    f"0050回測_{label[:3]}_{bt_start.strftime('%Y%m%d')}_{bt_end.strftime('%Y%m%d')}.csv",
                                    "text/csv",
                                    key=f"dl_bt_{label}"
                                )
                            else:
                                st.info("此期間無觸發進出訊號。")

st.divider()
st.markdown("<div style='text-align: center; color: #888888; font-size: 14px; padding: 10px;'>本系統由 Robert 開發，僅供技術分析研究，非投資買賣建議</div>", unsafe_allow_html=True)
