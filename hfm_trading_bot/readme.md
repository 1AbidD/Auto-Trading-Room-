# ai_engine/models/

Folder ini tempat menyimpan file model `.onnx` hasil training dari
`ml_pipeline/train_export_onnx.py`.

Contoh:
```
ai_engine/models/xauusd_m15.onnx
```

File `.onnx` **TIDAK** perlu (dan sebaiknya TIDAK) di-commit ke git kalau
ukurannya besar atau kamu sering re-train -- tambahkan `*.onnx` ke
`.gitignore` kalau perlu. Folder ini sengaja dikosongkan (cuma berisi file
placeholder ini) sampai kamu menjalankan pipeline training.

Cara generate model:
```bash
python -m ml_pipeline.train_export_onnx --csv ml_pipeline/data/XAUUSD_M15.csv \
    --output ai_engine/models/xauusd_m15.onnx
```

Cara pakai model ini di bot:
```bash
python run_bot.py --onnx-model ai_engine/models/xauusd_m15.onnx
```