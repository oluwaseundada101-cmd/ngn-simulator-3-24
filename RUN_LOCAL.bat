@echo off
echo === NGN NCLEX Simulator v5 ===
echo.
echo Installing dependencies...
pip install -r requirements.txt
echo.

set ADMIN_PASSWORD=myadminpass
set ANTHROPIC_API_KEY=your_real_antrhopic_key_here

echo Starting app...
streamlit run app.py --server.port 8501
pause
