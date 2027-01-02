"""Ambil harga D1 dan H4 dari MT5 (hanya baca). Yang sudah tersimpan dilewati, jadi aman diulang. Nama pasar boleh disebut: python ambil.py Cocoa Sugar"""
import sys, time, json, numpy as np, MetaTrader5 as mt5
from pathlib import Path
PASAR = {"valas": "EURUSD GBPUSD USDCHF USDJPY USDCAD AUDUSD NZDUSD USDMXN USDZAR USDNOK USDSEK USDPLN USDSGD", "emas_perak": "XAUUSD XAGUSD",
         "indeks": "AUS200 FRA40 JPN225 NETH25 SPA35 SUI20 UK100 USA30 USA500 USA100 GER40 HK50 USA2000", "minyak": "UKOIL.S USOIL.S",
         "komoditas": "Cocoa Coffee Copper Cotton Palladium Platinum Sugar", "obligasi": "EUBUND.F UKGILT.F US10YR.F", "kripto": "#BTCUSD #ETHUSD"}
SINI = Path(__file__).resolve().parent / "harga"
KOLOM = ("digits point volume_min volume_step trade_contract_size trade_tick_value trade_tick_size swap_mode swap_long swap_short swap_rollover3days currency_margin currency_profit spread").split()
if __name__ == "__main__":
    assert mt5.initialize(), mt5.last_error()
    for jenis, nama in PASAR.items():
        for s in nama.split():
            f = SINI / f"{s}.npz"; t0 = time.time()
            if f.exists() or (sys.argv[1:] and s not in sys.argv[1:]): continue
            lama = mt5.symbol_info(s).visible
            if not lama: mt5.symbol_select(s, True)
            d = {}
            for tf, kode, n in (("D1", mt5.TIMEFRAME_D1, 6000), ("H4", mt5.TIMEFRAME_H4, 32000)):
                kira = -1
                for _ in range(8):  # riwayat diunduh bertahap: ulangi sampai jumlahnya tidak bertambah
                    r = mt5.copy_rates_from_pos(s, kode, 0, n)
                    if r is not None and len(r) and len(r) == kira: break
                    kira = -1 if r is None else len(r); time.sleep(1)
                d[tf] = r
            i = mt5.symbol_info(s); info = {k: getattr(i, k) for k in KOLOM} | {"jenis": jenis}
            if not lama: mt5.symbol_select(s, False)  # kembalikan daftar Market Watch seperti semula
            if any(v is None or not len(v) for v in d.values()): print(s, "GAGAL", mt5.last_error(), flush=True); continue
            np.savez_compressed(f, info=json.dumps(info), **d)
            print(f"{s:9s} D1 {len(d['D1']):5d} sejak {time.strftime('%Y-%m', time.gmtime(d['D1']['time'][0]))} | H4 {len(d['H4']):6d} sejak {time.strftime('%Y-%m', time.gmtime(d['H4']['time'][0]))} | {time.time()-t0:.0f} dtk", flush=True)
    mt5.shutdown()
