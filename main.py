from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client, Client
import os
from dotenv import load_dotenv
from pathlib import Path
import google.generativeai as genai

# 載入 .env（位於 main.py 同目錄下）
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins = ["http://127.0.0.1:8000", "http://localhost:8000", "https://ai-hmw-api.onrender.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Supabase init
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
supabase = None
if SUPABASE_URL and SUPABASE_KEY:
    supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    print("✅ Supabase client configured")
else:
    print("❌ Supabase config missing")

# Google AI init
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
if GOOGLE_API_KEY:
    genai.configure(api_key=GOOGLE_API_KEY)
    print("✅ Google API Key configured")
else:
    print("⚠️ GOOGLE_API_KEY not set - AI features disabled")

@app.get("/")
def read_root():
    return {"message": "AI HMW Platform API is running!"}

@app.post("/upload/{product_id}")
async def upload_transcript(product_id: str, file: UploadFile = File(...), uploader: str = "anonymous"):
    if supabase is None:
        raise HTTPException(status_code=500, detail="Supabase client is not configured")
    try:
        content = await file.read()
        decoded_content = content.decode("utf-8")
        data = {
            "product_id": product_id,
            "uploader": uploader,
            "file_name": file.filename,
            "content": decoded_content
        }
        response = supabase.table("interview_transcripts").insert(data).execute()
        return {"message": "上傳成功", "data": response.data[0]}
    except Exception as e:
        print("Upload error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/analyze/{transcript_id}")
async def analyze_transcript(transcript_id: str):
    if not GOOGLE_API_KEY:
        raise HTTPException(status_code=500, detail="Server missing GOOGLE_API_KEY")
    if supabase is None:
        raise HTTPException(status_code=500, detail="Supabase client not configured")

    # 從 DB 抓逐字稿
    db_response = supabase.table("interview_transcripts").select("content").eq("id", transcript_id).execute()
    if not db_response.data:
        raise HTTPException(status_code=404, detail="找不到該份逐字稿")
    transcript_content = db_response.data[0]["content"]

    # 若逐字稿非常長，先截斷成較合理的長度以免超時或超過 token limit
    MAX_CHARS = 500_000  # 視情況可調整；此為保守值
    truncated = False
    if len(transcript_content) > MAX_CHARS:
        transcript_content = transcript_content[:MAX_CHARS]
        truncated = True
        print(f"Transcript too long; truncated to {MAX_CHARS} chars for analysis.")

    prompt = f"""
    你是一位專業的產品經理。請閱讀以下使用者訪談逐字稿，找出使用者的痛點，並為每個主要痛點發想一個 How Might We (HMW) 問題。
    請輸出 3 個 HMW，每行一個，不要多餘前言。

    訪談內容：
    {transcript_content}
    """

    # 從您 list_models 的結果中選幾個穩定且支援 generateContent 的模型 id 做嘗試（依照您帳號可用性而定）
    model_candidates = [
        "models/gemini-2.5-pro",
        "models/gemini-2.5-flash",
        "models/gemini-pro-latest",
        "models/gemini-2.5-pro-preview-06-05",
        "models/gemini-flash-latest"
    ]

    last_exc = None
    ai_text = None
    used_model = None

    for model_name in model_candidates:
        try:
            print(f"Trying model: {model_name}")
            model = genai.GenerativeModel(model_name)
            resp = model.generate_content(prompt)
            # 取回文字結果（不同 SDK 版本可能回傳格式不同）
            ai_text = getattr(resp, "text", None) or str(resp)
            used_model = model_name
            break
        except Exception as e:
            last_exc = e
            print(f"Model {model_name} failed: {e}. Trying next...")

    if not ai_text:
        # 全部嘗試失敗 -> 顯示最後一個錯誤
        err_msg = str(last_exc) if last_exc else "Unknown AI error"
        print("AI analysis failed for all candidate models:", err_msg)
        raise HTTPException(status_code=500, detail=f"AI Analysis Failed: {err_msg}")

    result = {
        "transcript_id": transcript_id,
        "used_model": used_model,
        "ai_analysis_result": ai_text
    }
    if truncated:
        result["note"] = f"Transcript was truncated to {MAX_CHARS} chars before analysis."

    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)