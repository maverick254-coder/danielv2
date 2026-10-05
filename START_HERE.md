# 🚀 START HERE - Daniel AI Quick Launch

## The Simple Version

You need **TWO terminal windows** to run Daniel AI.

Launcher scripts are now in `scripts/launchers/`.

### Terminal 1: Start the Backend
```bash
cd m:\daniel_ai
.\.venv\Scripts\Activate.ps1
python -m backend.runtime_layer.api_server
```

Wait for:
```
✅ 🚀 Starting Daniel API Server on http://localhost:5000
```

### Terminal 2: Start the Frontend
```bash
cd m:\daniel_ai\Daniel-ui
npm run dev
```

Wait for:
```
➜  Local:   http://localhost:3090/
```

### Browser: Open and Use
1. Go to **http://localhost:3090**
2. You should see green "API Connected" in top-right
3. Type a message and press Enter
4. Click the mic button to speak

---

## That's It!

The UI now **actually works**:

✅ **Chat**: Type or speak, get responses  
✅ **Microphone**: Speaks to AI, recognizes speech  
✅ **Status**: Green dot shows API is connected  
✅ **Errors**: Clear messages if something breaks  

---

## If Something Goes Wrong

### "I encountered an error"
→ Check that BOTH terminals have the servers running  
→ Look at the top-right for red "API Offline" banner

### "Microphone doesn't work"
→ Grant browser permission when asked  
→ Check F12 console for errors  
→ Try typing instead

### "I see a red banner"
→ The API server crashed  
→ Stop it (Ctrl+C) and restart: `python -m backend.runtime_layer.api_server`

---

## What Changed

**Before**: UI was pretty but not connected to anything  
**Now**: UI talks to backend, gets real responses

**Before**: Microphone button did nothing  
**Now**: Click mic, speak, message submits automatically  

**Before**: Chat errors were confusing  
**Now**: Clear error messages tell you what's wrong

---

## Ready to Code More?

See these files for details:
- `Daniel-ui/README.md` - Frontend project notes and scripts
- `QUICK_START.md` - Full troubleshooting guide
- `BACKEND_INTEGRATION_COMPLETE.md` - Technical details
- `GLASSMORPHISM_IMPLEMENTATION.md` - UI/UX features

Now go chat with Daniel! 💬
