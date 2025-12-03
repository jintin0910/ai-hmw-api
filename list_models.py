import os
from dotenv import load_dotenv
import google.generativeai as genai
from pathlib import Path

# 載入 api 目錄下的 .env
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

API_KEY = os.environ.get("GOOGLE_API_KEY")
if not API_KEY:
    print("請先在 api/.env 設定 GOOGLE_API_KEY")
    raise SystemExit(1)

genai.configure(api_key=API_KEY)

# 嘗試列出模型（若套件 API 不同，會顯示錯誤）
try:
    models = genai.list_models()  # 大多數 SDK 提供 list_models 或等價函式
    print("---- models ----")
    for m in models:
        # 印出模型 ID 與原始資訊，方便您選擇
        print(m)
except Exception as e:
    print("列出模型時發生錯誤：", e)
    print("如果 list_models() 在您使用的版本不存在，請到 Google Cloud Console / AI Studio 的 Models 頁面查看可用模型。")