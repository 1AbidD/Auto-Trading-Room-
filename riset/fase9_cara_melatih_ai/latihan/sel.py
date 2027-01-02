#%% md
# Latihan berat Qwen3.5 4B untuk HFM Desk

**Cara pakai:** pilih GPU **A100** (Runtime > Change runtime type), lalu **Runtime > Run all**. Setujui akses Google Drive saat diminta.

- Yang dilatih: membaca angka dengan benar, mengikuti aturan, dan adil antara BUY, SELL, dan HOLD. Semua jawaban dihitung program. Ini **bukan** latihan menebak harga emas dan tidak menjamin untung.
- Hasil disimpan ke Google Drive folder `hfm_latihan` setiap bagian selesai. Kalau terputus, jalankan **Run all** lagi, latihan lanjut dari bagian terakhir.
- Tarif yang terlihat 1 Januari 2027: A100 80 GB 13,1 unit per jam, L4 2,73 unit per jam.
- Setelah selesai, mesin Colab dimatikan otomatis supaya unit tidak terbuang.

#%% code
# 1. Setelan, GPU, dan Google Drive
import os, shutil, subprocess, time
JAM_MAKS = 10.0        # batas satu sesi; sisanya dilanjutkan di sesi berikutnya
BAGIAN_SFT = 3         # belajar dari contoh: 3 bagian, soalnya selalu baru
SOAL_PER_BAGIAN = 5000
PUTARAN_RL = 12        # belajar dari hadiah: berhenti lebih awal kalau tidak membaik lagi
LANGKAH_RL = 150
MATIKAN_SETELAH_SELESAI = True
T_MULAI = globals().get("T_MULAI", time.time())
nama_gpu, vram = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True).stdout.strip().split("\n")[0].rsplit(", ", 1)
VRAM = int(vram) / 1024
print(f"GPU: {nama_gpu}, {VRAM:.0f} GB")
assert "T4" not in nama_gpu and VRAM > 20, "Pilih A100, G4, atau L4. T4 tidak bisa menjalankan format angka yang dibutuhkan Qwen3.5."
from google.colab import drive
SIMPAN, DRIVE = "/content/hfm_latihan", "/content/drive/MyDrive/hfm_latihan"
def sambung_drive(menit):
    """Simpanan di Drive selalu menang atas simpanan sementara di mesin ini."""
    global SIMPAN
    drive.mount("/content/drive", timeout_ms=int(menit * 60000)); os.makedirs(DRIVE, exist_ok=True)
    if not os.path.exists(f"{DRIVE}/keadaan.json"): shutil.copytree(SIMPAN, DRIVE, dirs_exist_ok=True)
    SIMPAN = DRIVE; print("Simpanan memakai Google Drive")
os.makedirs(SIMPAN, exist_ok=True)
try: sambung_drive(2)
except Exception as e: print("Izin Drive belum diberikan, ditanyakan lagi sebelum latihan berat:", type(e).__name__)
os.makedirs("/content/kerja/desk", exist_ok=True)
%cd /content/kerja

#%% code
# 2. Pasang alat (susunan versi dari notebook resmi Unsloth untuk Qwen3.5)
!pip install --upgrade -qqq uv
import numpy, PIL
!uv pip install -qqq "torch==2.8.0" "triton>=3.3.0" numpy=={numpy.__version__} pillow=={PIL.__version__} torchvision "torchaudio==2.8.0" bitsandbytes xformers==0.0.32.post2 "unsloth_zoo[base] @ git+https://github.com/unslothai/unsloth-zoo" "unsloth[base] @ git+https://github.com/unslothai/unsloth"
!uv pip install -qqq --no-deps "torchcodec==0.7.0"
!uv pip install -qqq --upgrade --no-deps "tokenizers>=0.22.0,<=0.23.0" trl==0.22.2 unsloth unsloth_zoo
!uv pip install -qqq transformers==5.2.0
!unsloth install-kernels
!uv pip install -qqq --no-deps --upgrade "torchao>=0.16.0"
!uv pip list 2>/dev/null | grep -iE "^(torch|transformers|trl|unsloth|peft|datasets) "

#%% md
Sel-sel berikut menuliskan kode prompt bot yang asli, pembuat soal, dan soal ujian. Tidak ada kata sandi atau nomor akun di dalamnya.

#%% code
BERKAS

#%% code
# 3. Buat soal di latar belakang sambil model dimuat
import concurrent.futures as cf, multiprocessing as mp, sys
sys.path.insert(0, "/content/kerja")
import soal
soal._self_check()
BARU = ("aturan_4", "aturan_8", "aturan_10")  # tiga jenis aturan yang tidak pernah dilatih, untuk mengukur paham atau hafal
kolam = cf.ProcessPoolExecutor(max(2, min(8, os.cpu_count() - 2)), mp_context=mp.get_context("spawn"))
soal_sft = {b: kolam.submit(soal.build, 100 + b, SOAL_PER_BAGIAN, 0.35, BARU) for b in range(BAGIAN_SFT)}
soal_rl = {r: kolam.submit(soal.build, 1000 + r, 1200, 0.5, BARU) for r in range(PUTARAN_RL)}
soal_uji = kolam.submit(soal.build, 9, 480, 0.4)

#%% code
# 4. Model, alat simpan, alat ujian
from unsloth import FastVisionModel  # harus sebelum torch/transformers
import base64, gc, gzip, hashlib, json, math, random, shutil, threading
import numpy as np, torch
from collections import defaultdict
from peft import get_peft_model_state_dict, set_peft_model_state_dict
from safetensors.torch import load_file, save_file
assert torch.cuda.is_bf16_supported()
PANJANG = 4608
model, olah = FastVisionModel.from_pretrained("unsloth/Qwen3.5-4B", max_seq_length=PANJANG, load_in_4bit=False, fast_inference=False)
model = FastVisionModel.get_peft_model(model, finetune_vision_layers=False, finetune_language_layers=True, finetune_attention_modules=True, finetune_mlp_modules=True,
                                       r=64, lora_alpha=64, lora_dropout=0, bias="none", random_state=3407, use_gradient_checkpointing="unsloth")
tok = getattr(olah, "tokenizer", olah); tok.padding_side = "left"
for m in model.modules():  # Qwen3.5 menyimpan catatan posisi dari jawaban terakhir; kalau tidak dibuang, latihan sesudah ujian gagal karena jumlah soalnya beda
    if hasattr(m, "rope_deltas"): m.register_forward_pre_hook(lambda m, a, k: setattr(m, "rope_deltas", None) if k.get("past_key_values") is None else None, with_kwargs=True)
BATCH_UJI, TOKEN_SFT, BATCH_RL = (96, 40000, 8) if VRAM > 70 else (48, 20000, 8) if VRAM > 35 else (24, 10000, 4)

DETAK = [time.time()]
def catat(*x):
    DETAK[0] = time.time(); baris = time.strftime("%d %b %H:%M ") + " ".join(str(i) for i in x); print(baris, flush=True)
    with open(f"{SIMPAN}/catatan.txt", "a") as f: f.write(baris + "\n")
def penjaga():
    """Kalau 45 menit tidak ada kabar (macet atau galat dan tidak ada yang melihat), mesin dimatikan. Simpanan di Drive aman."""
    while time.time() - DETAK[0] < 45 * 60: time.sleep(30)
    from google.colab import runtime; runtime.unassign()
threading.Thread(target=penjaga, daemon=True).start()
def sisa_jam(): return JAM_MAKS - (time.time() - T_MULAI) / 3600
def teks(pesan):
    t = tok.apply_chat_template(pesan, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    assert t.endswith("</think>\n\n"), "format obrolan berbeda dari yang dipakai Ollama: " + repr(t[-60:]); return t
def simpan_lora(nama):
    sd = {k: v.detach().cpu().contiguous().clone() for k, v in get_peft_model_state_dict(model, save_embedding_layers=False).items()}
    save_file(sd, f"/content/{nama}.safetensors"); shutil.copy(f"/content/{nama}.safetensors", f"{SIMPAN}/{nama}.tmp"); os.replace(f"{SIMPAN}/{nama}.tmp", f"{SIMPAN}/{nama}.safetensors")
def muat_lora(nama):
    sd = load_file(f"{SIMPAN}/{nama}.safetensors"); hasil = set_peft_model_state_dict(model, sd)
    assert not hasil.unexpected_keys, hasil.unexpected_keys[:3]
    kini = get_peft_model_state_dict(model, save_embedding_layers=False); assert set(kini) == set(sd) and all(torch.allclose(kini[k].float().cpu(), sd[k].float(), atol=1e-3) for k in list(sd)[:20]), "bobot simpanan tidak termuat utuh"
def baca_keadaan():
    f = f"{SIMPAN}/keadaan.json"; return json.load(open(f)) if os.path.exists(f) else {"sft": 0, "rl": 0, "terbaik": -1, "diam": 0, "hasil": {}, "selesai": False}
keadaan = baca_keadaan()
def simpan_keadaan():
    with open(f"{SIMPAN}/keadaan.tmp", "w") as f: json.dump(keadaan, f, indent=1)
    os.replace(f"{SIMPAN}/keadaan.tmp", f"{SIMPAN}/keadaan.json")
def lanjutkan():
    if keadaan["sft"] or keadaan["rl"]: muat_lora("lora_terakhir"); catat(f"Lanjut dari simpanan: contoh {keadaan['sft']}/{BAGIAN_SFT}, hadiah {keadaan['rl']}/{PUTARAN_RL}")

def jawab(pesan, batch=None, acak=False, maks=420):
    FastVisionModel.for_inference(model); batch = batch or BATCH_UJI; t = [teks(p) for p in pesan]; urut = sorted(range(len(t)), key=lambda i: -len(t[i])); out = [None] * len(t); s = 0
    while s < len(urut):
        ids = urut[s:s + batch]; x = tok([t[i] for i in ids], return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
        try:
            with torch.inference_mode(): y = model.generate(**x, max_new_tokens=maks, use_cache=True, pad_token_id=tok.pad_token_id, **({"do_sample": True, "temperature": 1.0, "top_p": 1.0, "top_k": 0} if acak else {"do_sample": False}))
        except torch.cuda.OutOfMemoryError:
            if batch < 4: raise
            batch //= 2; gc.collect(); torch.cuda.empty_cache(); continue
        for i, k in zip(ids, y[:, x["input_ids"].shape[1]:]): out[i] = tok.decode(k, skip_special_tokens=True).strip()
        s += len(ids)
    FastVisionModel.for_training(model); torch.cuda.empty_cache(); return out

UJIAN = json.loads(gzip.decompress(base64.b64decode(open("ujian.b64").read())))
def ujian(nama):
    """Ujian resmi: 72 soal aturan dan 32 pasang grafik terbalik, sama persis dengan di laptop. Hanya untuk dilaporkan, tidak dipakai memilih model."""
    kunci = {"rationale": "", "action": ""}; a = jawab([m for _, m, _ in UJIAN["aturan"]]); benar = sum(soal.verdict(x, kunci) == t for x, (*_, t) in zip(a, UJIAN["aturan"]))
    b = jawab([m for _, p, q in UJIAN["cermin"] for m in (p, q)]); v = [soal.verdict(x, kunci) for x in b]; pas = [p for p, q in zip(v[::2], v[1::2]) if p in soal.OPP and soal.OPP[p] == q]; balik, arah = len(pas), sum(p != "HOLD" for p in pas)
    keadaan["hasil"][nama] = {"aturan": benar, "cermin": balik, "cermin_berarah": arah, "hold": v.count("HOLD"), "rusak": v.count(None)}; simpan_keadaan()
    catat(f"UJIAN {nama}: aturan {benar}/72, grafik terbalik {balik}/32 (berarah {arah}), HOLD {v.count('HOLD')}/64, JSON rusak {v.count(None)}")
    with open(f"{SIMPAN}/jawaban_{nama}.json", "w") as f: json.dump({"aturan": a, "cermin": b}, f)
def nilai_dev(nama):
    """Soal latihan baru yang tidak pernah dilatih. Rata-rata per jenis soal, dipakai memilih model terbaik."""
    rows = soal_uji.result(); a = jawab([m for _, m, _ in rows]); per = defaultdict(list)
    for x, (k, _, g) in zip(a, rows): per["aturan_baru" if k in BARU else "aturan" if k.startswith("aturan") else k].append(soal.verdict(x, g) == next(g[v] for v in soal.VERDICT if v in g))
    nilai = float(np.mean([np.mean(v) for v in per.values()])); salah = sum(soal.false_claims(x) for x in a)
    catat(f"nilai {nama}: {nilai:.1%} |", ", ".join(f"{k} {np.mean(v):.0%}" for k, v in sorted(per.items())), f"| klaim angka salah {salah} dari {len(a)} jawaban"); return nilai
def catat_terbaik(nilai):
    naik = nilai > keadaan["terbaik"] + 0.002
    if naik: keadaan["terbaik"] = nilai; simpan_lora("lora_terbaik")
    return naik
lanjutkan()
catat(f"Model siap di {nama_gpu}, memori terpakai {torch.cuda.memory_allocated() / 1e9:.1f} GB, yang dilatih {sum(p.numel() for p in model.parameters() if p.requires_grad) / 1e6:.0f} juta angka")

#%% code
# 5. Mesin latihan
def latih_contoh(rows, lr_di, nama, per_langkah=32):
    """Belajar dari contoh. Hanya jawabannya yang dihitung, bukan soalnya."""
    global TOKEN_SFT
    data = []
    for _, m, g in rows:
        p = tok(teks(m), add_special_tokens=False)["input_ids"]; j = tok((g if isinstance(g, str) else json.dumps(g)) + tok.eos_token, add_special_tokens=False)["input_ids"]
        if len(p) + len(j) <= PANJANG: data.append((p, j))
    rng = random.Random(len(data)); rng.shuffle(data); langkah = [sorted(data[i:i + per_langkah], key=lambda d: len(d[0]) + len(d[1])) for i in range(0, len(data), per_langkah)]
    par = [p for p in model.parameters() if p.requires_grad]; opt = torch.optim.AdamW(par, lr=1e-5, weight_decay=0.01, betas=(0.9, 0.95)); FastVisionModel.for_training(model); catatan, t0 = [], time.time()
    def satu(batch, bagi):
        n, k = max(len(p) + len(j) for p, j in batch), max(len(j) for _, j in batch) + 1
        ids = torch.full((len(batch), n), tok.pad_token_id); mask = torch.zeros((len(batch), n), dtype=torch.long); lab = torch.full((len(batch), n), -100)
        for r, (p, j) in enumerate(batch): ids[r, n - len(p) - len(j):] = torch.tensor(p + j); mask[r, n - len(p) - len(j):] = 1; lab[r, n - len(j):] = torch.tensor(j)
        with torch.autocast("cuda", dtype=torch.bfloat16): logits = model(input_ids=ids.cuda(), attention_mask=mask.cuda(), logits_to_keep=k, use_cache=False).logits[:, -k:-1]
        target = lab[:, -(k - 1):].cuda(); m = target != -100; loss = torch.nn.functional.cross_entropy(logits[m].float(), target[m], reduction="sum"); (loss / bagi).backward(); return loss.item()
    for s, batch in enumerate(langkah):
        for gr in opt.param_groups: gr["lr"] = lr_di(s / len(langkah)) * min(1, (s + 1) / 20)
        bagi = sum(len(j) for _, j in batch); i = 0; jumlah = 0.0
        while i < len(batch):
            e = i + 1
            while e < len(batch) and (e - i + 1) * (len(batch[e][0]) + len(batch[e][1])) <= TOKEN_SFT: e += 1
            try: jumlah += satu(batch[i:e], bagi)
            except torch.cuda.OutOfMemoryError:
                if e - i == 1: raise
                TOKEN_SFT = int(TOKEN_SFT * 0.6); opt.zero_grad(set_to_none=True); i, jumlah = 0, 0.0; gc.collect(); torch.cuda.empty_cache(); catat("memori penuh, potongan dikecilkan ke", TOKEN_SFT); continue
            i = e
        norma = torch.nn.utils.clip_grad_norm_(par, 1.0); assert math.isfinite(jumlah) and torch.isfinite(norma), "angka latihan rusak (NaN)"
        opt.step(); opt.zero_grad(set_to_none=True); catatan.append(jumlah / bagi)
        if s % 20 == 19 or s + 1 == len(langkah): catat(f"{nama} langkah {s + 1}/{len(langkah)}, kesalahan {np.mean(catatan[-20:]):.4f}, {(time.time() - t0) / (s + 1):.1f} dtk per langkah")
    del opt; gc.collect(); torch.cuda.empty_cache(); return catatan

from datasets import Dataset
from transformers import TrainerCallback
from trl import GRPOConfig, GRPOTrainer
RL = []
def hadiah(prompts, completions, kunci, soalnya, **_):
    n = [soal.reward(c if isinstance(c, str) else c[0]["content"], json.loads(k), q) for c, k, q in zip(completions, kunci, soalnya)]; RL.append(n); return n
class Pantau(TrainerCallback):
    def on_step_end(self, args, state, control, **kw):
        if state.global_step % 25 == 0: catat(f"  hadiah langkah {state.global_step}/{args.max_steps}, rata-rata {np.mean([x for n in RL[-100:] for x in n]):.3f}, {(time.time() - self.t0) / state.global_step:.1f} dtk per langkah")
        if sisa_jam() < 0.6: control.should_training_stop = True
    def on_train_begin(self, *a, **kw): self.t0 = time.time()
def latih_hadiah(rows, langkah, lr=5e-6):
    """Belajar dari hadiah (GRPO), memakai setelan notebook resmi Unsloth."""
    RL.clear(); data = Dataset.from_list([{"prompt": teks(m), "kunci": json.dumps(g), "soalnya": m[1]["content"]} for _, m, g in rows])
    args = GRPOConfig(learning_rate=lr, adam_beta1=0.9, adam_beta2=0.99, weight_decay=0.1, warmup_ratio=0.1, lr_scheduler_type="cosine", optim="adamw_8bit", logging_steps=25, log_completions=False,
                      per_device_train_batch_size=BATCH_RL, num_generations=BATCH_RL, gradient_accumulation_steps=4, max_prompt_length=PANJANG - 440, max_completion_length=420, temperature=1.0,
                      max_steps=langkah, save_strategy="no", max_grad_norm=0.1, report_to="none", output_dir="/content/rl", bf16=True, disable_tqdm=True,
                      importance_sampling_level="sequence", mask_truncated_completions=False, loss_type="dr_grpo")
    FastVisionModel.for_training(model); tr = GRPOTrainer(model=model, processing_class=tok, reward_funcs=[hadiah], args=args, train_dataset=data, callbacks=[Pantau()]); tr.train(); del tr; gc.collect(); torch.cuda.empty_cache()

#%% code
# 6. Uji asap: setiap mesin dicoba sebentar dulu, supaya kesalahan ketahuan di menit awal, bukan di jam ke-8
if keadaan.get("asap") != nama_gpu:  # diulang kalau jenis GPU berganti, karena ukuran memorinya lain
    awal = {k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model, save_embedding_layers=False).items()}
    kecil = [r for r in soal_uji.result() if r[0] in BARU][:16] + sorted(soal_uji.result(), key=lambda r: -len(r[1][1]["content"]))[:16]
    jawab([m for _, m, _ in kecil])  # urutan aslinya juga ujian dulu, baru latihan
    k = latih_contoh(kecil * 12, lambda f: 1e-4, "uji asap"); assert k[-1] < k[0] * 0.7, f"kesalahan tidak turun: {k}"
    simpan_lora("lora_asap"); sidik = {n: v.float().cpu().sum().item() for n, v in list(get_peft_model_state_dict(model, save_embedding_layers=False).items())[:6]}
    set_peft_model_state_dict(model, awal); muat_lora("lora_asap"); assert all(abs(v - get_peft_model_state_dict(model, save_embedding_layers=False)[n].float().cpu().sum().item()) < 1e-2 for n, v in sidik.items())
    latih_hadiah(kecil, 2); assert RL, "mesin hadiah tidak jalan"
    set_peft_model_state_dict(model, awal); os.remove(f"{SIMPAN}/lora_asap.safetensors"); keadaan["asap"] = nama_gpu; simpan_keadaan(); catat(f"Uji asap lolos. Memori puncak {torch.cuda.max_memory_allocated() / 1e9:.0f} GB, sudah {(time.time() - T_MULAI) / 60:.0f} menit")

#%% code
# 7. Nilai awal sebelum dilatih, dan simpan kemampuan membaca berita supaya tidak hilang
if "sebelum" not in keadaan["hasil"]: ujian("sebelum")
if "nilai_awal" not in keadaan:
    keadaan["nilai_awal"] = nilai_dev("sebelum"); simpan_keadaan()
if not os.path.exists(f"{SIMPAN}/berita.json"):
    b = soal.news_questions(5, 400); a = jawab([m for _, m, _ in b]); baik = [(k, m, json.dumps(json.loads(x))) for (k, m, g), x in zip(b, a) if soal.verdict(x, g)]
    with open(f"{SIMPAN}/berita.json", "w") as f: json.dump(baik, f)
    catat(f"contoh berita dari model asli: {len(baik)}/400")
# Aturan tertulis dicontohkan dengan jawaban benar milik model asli. Kunci yang berpola pendek membuatnya menghafal: aturan yang tak pernah dilatih turun dari 87% ke 59%.
if not os.path.exists(f"{SIMPAN}/aturan_asli.json"):
    rng = np.random.default_rng(6); b = [q for q in (soal.rule_question(rng) for _ in range(2400)) if q[0] not in BARU]; a = jawab([m for _, m, _ in b]); per = defaultdict(list)
    for (k, m, g), x in zip(b, a):
        if soal.verdict(x, g) == g["action"] and not soal.false_claims(x): per[g["action"]].append((k, m, json.dumps(json.loads(x))))
    n = min(len(per[v]) for v in ("BUY", "SELL", "HOLD")); pilih = [r for v in per.values() for r in v[:n]]; random.Random(6).shuffle(pilih)
    with open(f"{SIMPAN}/aturan_asli.json", "w") as f: json.dump(pilih, f)
    catat(f"contoh aturan dari model asli: {sum(map(len, per.values()))} benar dari {len(b)}, dipakai {len(pilih)}")

#%% code
# 7b. Latihan berat butuh Google Drive, supaya hasil berjam-jam tidak hilang kalau terputus
if SIMPAN != DRIVE:
    catat("Menunggu izin Google Drive, paling lama 30 menit"); sambung_drive(30); keadaan = baca_keadaan(); lanjutkan()

#%% code
# 8. Latihan berat 1: belajar dari contoh
berita, asli = (json.load(open(f"{SIMPAN}/{n}.json")) for n in ("berita", "aturan_asli"))
for b in range(keadaan["sft"], BAGIAN_SFT):
    if sisa_jam() < 1.5: catat("Waktu sesi hampir habis, lanjutkan dengan Run all nanti"); break
    lr = lambda f: 1e-4 * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (b + f) / BAGIAN_SFT)))
    latih_contoh([r for r in soal_sft[b].result() if not r[0].startswith("aturan")] + berita[b::BAGIAN_SFT] + asli[b::BAGIAN_SFT], lr, f"contoh {b + 1}/{BAGIAN_SFT}")
    catat_terbaik(nilai_dev(f"contoh {b + 1}")); simpan_lora("lora_terakhir"); keadaan["sft"] = b + 1; simpan_keadaan()
if keadaan["sft"] == BAGIAN_SFT and "setelah_contoh" not in keadaan["hasil"]: ujian("setelah_contoh")

#%% code
# 9. Latihan berat 2: belajar dari hadiah, khusus soal yang masih sering salah
for r in range(keadaan["rl"] if keadaan["sft"] == BAGIAN_SFT else PUTARAN_RL, PUTARAN_RL):
    if keadaan["diam"] >= 3: catat("Tiga putaran tanpa kemajuan, latihan hadiah dihentikan"); break
    if sisa_jam() < 1.5: catat("Waktu sesi hampir habis"); break
    calon = soal_rl[r].result(); a = jawab([m for _, m, _ in calon for _ in range(3)], acak=True)
    n = [np.mean([soal.reward(x, g, m[1]["content"]) for x in a[3 * i:3 * i + 3]]) for i, (_, m, g) in enumerate(calon)]; sulit = [c for c, v in zip(calon, n) if v < 0.95]; mudah = [c for c, v in zip(calon, n) if v >= 0.95]
    catat(f"putaran {r + 1}: {len(sulit)} dari {len(calon)} soal masih sulit, rata-rata hadiah {np.mean(n):.3f}")
    if len(sulit) < 40: catat("Soal sulit terlalu sedikit, hadiah tidak lagi mengajarkan apa pun"); keadaan["diam"] = 3; simpan_keadaan(); break
    pilih = sulit * math.ceil(LANGKAH_RL * 4 * 0.85 / len(sulit)); pilih = pilih[:int(LANGKAH_RL * 4 * 0.85)] + mudah[:int(LANGKAH_RL * 4 * 0.15)]; random.Random(r).shuffle(pilih)
    latih_hadiah(pilih, LANGKAH_RL); naik = catat_terbaik(nilai_dev(f"hadiah {r + 1}")); keadaan["diam"] = 0 if naik else keadaan["diam"] + 1
    simpan_lora("lora_terakhir"); keadaan["rl"] = r + 1; simpan_keadaan()
TUNTAS = keadaan["sft"] == BAGIAN_SFT and (keadaan["rl"] == PUTARAN_RL or keadaan["diam"] >= 3)
catat("Semua latihan tuntas" if TUNTAS else "Sesi ini berhenti karena batas waktu. Run all lagi untuk melanjutkan; hasil sementara tetap dibuat")

#%% code
# 10. Ujian akhir model terbaik, lalu jadikan satu berkas untuk Ollama
muat_lora("lora_terbaik"); ujian("akhir"); nilai_dev("akhir")
from pathlib import Path
FastVisionModel.for_inference(model); model.save_pretrained_gguf("/content/gguf", olah, quantization_method="q4_k_m")
gguf = max((p for akar in ("/content", "/content/kerja") for p in Path(akar).glob("gguf*/**/*.gguf") if "mmproj" not in p.name.lower()), key=lambda p: ("q4_k_m" in p.name.lower(), p.stat().st_size))
tujuan = f"{SIMPAN}/hfm-qwen35-4b-q4_k_m.gguf"; shutil.copy(gguf, tujuan); sidik = hashlib.sha256(open(tujuan, "rb").read()).hexdigest()
assert sidik == hashlib.sha256(open(gguf, "rb").read()).hexdigest(), "salinan di Drive tidak utuh"
keadaan["selesai"] = TUNTAS; keadaan["gguf"] = {"ukuran": os.path.getsize(tujuan), "sha256": sidik}; simpan_keadaan()
catat(f"Berkas siap di Drive: {os.path.basename(tujuan)}, {os.path.getsize(tujuan) / 1e9:.2f} GB, sidik jari {sidik}")
for nama, h in keadaan["hasil"].items(): catat(f"{nama:15s} aturan {h['aturan']}/72  grafik terbalik {h['cermin']}/32")

#%% code
# 11. Matikan mesin supaya unit tidak terbuang
drive.flush_and_unmount()
if MATIKAN_SETELAH_SELESAI:
    from google.colab import runtime
    time.sleep(20); runtime.unassign()
