# 出典名の統一: 「型番_資料の種類[_Ver.x]_資料番号.pdf」
import re
NUM = re.compile(r"(TD|SP)\s*61\s*-\s*(\d{4,5})\s*([A-Z]{0,2})(?![A-Za-z0-9])")
KIND = [("コマンドリファレンス", r"CommandReference|コマンドリファレンス"), ("ログ・トラップ一覧", r"Lo[gt]Trap|ログトラップ"), ("MIB仕様", r"MibSpec|MIB"),
        ("リリースノート", r"ReleaseNote|リリースノート"), ("ハードウェアマニュアル", r"Hardware_?[mM]anual|ハードウ[ェエ]アマニュアル"),
        ("保守マニュアル", r"Maintenance|保守マニュアル"), ("アプリケーションノート", r"ApplicationNote"), ("標準仕様書", r"Specification|仕様書|SP61-")]
MODEL = re.compile(r"(?:XGMC|CGMC|XGML|CGML|GMC|X2L|XGAL|OPL|OPX|PSU)-[A-Z]?\d{3,4}[A-Z0-9]*(?:-[A-Z]{1,3}\d*)?(?:-PSR|-DC48V)?|(?:H-|A-)[A-Z0-9]+(?:[-_][A-Z0-9+]+)*(?:／[A-Zx\-]+)?")
MANUAL = {   # 自動で決められない名前(旧名 → 新名)
 "SP61-90361A.pdf": "H-SX-SFP・H-LX-SFP_標準仕様書_SP61-90361A.pdf",
 "SP61-90362.pdf": "H-LX40-SFP_標準仕様書_SP61-90362.pdf",
 "TD61-4278.pdf": "GMC-2001_保守マニュアル_TD61-4278.pdf",
 "XGMC-2001LDW保守マニュアル_ TD61-4310.pdf": "XGMC-2001LDW_保守マニュアル_TD61-4310.pdf",
 "XGMC2016_リリースノートTD61-3899C.pdf": "XGMC-2016_リリースノート_Ver.1.03_TD61-3899C.pdf",
 "XGMC2016_リリースノートTD61-3954F.pdf": "XGMC-2016_リリースノート_Ver.1.04_TD61-3954F.pdf",
 "XGMC2gWare 1.03.-- リリースノートTD61-3905B.pdf": "GMC-2001_リリースノート_Ver.1.03_TD61-3905B.pdf",
 "XGMC2gWare 1.04.-- リリースノートTD61-3962F.pdf": "GMC-2001_リリースノート_Ver.1.04_TD61-3962F.pdf",
 "XGMC2Ware 1.03.-- リリースノート TD61-3724C.pdf": "XGMC-2001L_リリースノート_Ver.1.03_TD61-3724C.pdf",
 "XGMC2Ware 1.04.-- リリースノートTD61-3958F.pdf": "XGMC-2001L_リリースノート_Ver.1.04_TD61-3958F.pdf",
 "ApplicationNotes_WDM_connecting_for_XGMC-2016_TD61-5287B (1).pdf": "XGMC-2016_アプリケーションノート(WDM接続)_TD61-5287B.pdf",
 "GM3200-MAN_J.pdf": "GM3200_取扱説明書_MAN_J版.pdf",
 "付録_GM3200-MAN_J.pdf": "GM3200_取扱説明書_MAN_J版_付録.pdf",
 "ME100.pdf": "ME100_製品紹介.pdf",
 "BX80-SFP仕様書　SP61-90488A.pdf": "H-BX80-SFP_標準仕様書_SP61-90488A.pdf",
 "H-LX80-SFP仕様書.pdf": "H-LX80-SFP_標準仕様書_SP61-90405A.pdf",
 "LR-XFP標準仕様書SP61-90376.pdf": "H-LR-XFP_標準仕様書_SP61-90376.pdf",
 "SP61-90363B_H-T-SFP／R、H-T-SFP／R-A.pdf": "H-T-SFP／R・H-T-SFP／R-A_標準仕様書_SP61-90363B.pdf",
 "SP61-90434B_OPX-3016DW標準仕様書.pdf": "OPX-3016DW_標準仕様書_SP61-90434B.pdf",
 "SP61-90598_H-BX60-SFP-D／U.pdf": "H-BX60-SFP-D／U_標準仕様書_SP61-90598.pdf",
 "SP61-90623A_H-LR4-CFP4.pdf": "H-LR4-CFP4_標準仕様書_SP61-90623A.pdf",
 "SP61-90669A_H-BX20-SFP／I-x.pdf": "H-BX20-SFP／I-x_標準仕様書_SP61-90669A.pdf",
 "SP61-90670A_H-BX40-SFP／I-x.pdf": "H-BX40-SFP／I-x_標準仕様書_SP61-90670A.pdf",
 "SP61-90684A_H-LR4-QSFP28.pdf": "H-LR4-QSFP28_標準仕様書_SP61-90684A.pdf",
 "SP61-90781_A-EDFA_BP-XFP.pdf": "A-EDFA_BP-XFP_標準仕様書_SP61-90781.pdf",
 "SP61-90782_A-EDFA_PP-XFP.pdf": "A-EDFA_PP-XFP_標準仕様書_SP61-90782.pdf",
 "Specification_for_AC Power Cord_HC-PC200V-C14_SP61-90517C.pdf": "ACコード(HC-PC200V-C14)_標準仕様書_SP61-90517C.pdf",
 "Hardware_manual_for_OPL_TD61-4646F.pdf": "OPLシリーズ_ハードウェアマニュアル_TD61-4646F.pdf",
 "Transceiver_list_for_Transport_Products_TD61-3449F[1].pdf": "適合トランシーバ対応表(GMX・GMC・XGMC)_TD61-3449F.pdf",
 # 受領資料
 "H-10T-SFP+_SP61-90857.pdf": "H-10T-SFP+_標準仕様書_SP61-90857.pdf", "H-LR-SFP+A_SP61-90671A.pdf": "H-LR-SFP+A_標準仕様書_SP61-90671A.pdf",
 "H-LR-SFP+I_SP61-90672.pdf": "H-LR-SFP+I_標準仕様書_SP61-90672.pdf", "H-SR-SFP+A_SP61-90770A.pdf": "H-SR-SFP+A_標準仕様書_SP61-90770A.pdf",
 "H-SR-SFP+_SP61-90429B.pdf": "H-SR-SFP+_標準仕様書_SP61-90429B.pdf", "H-DW2-CFP2／DCO_SP61-90877.pdf": "H-DW2-CFP2／DCO_標準仕様書_SP61-90877.pdf",
 "H-LR4-QSFP28-A_SP61-90758A.pdf": "H-LR4-QSFP28-A_標準仕様書_SP61-90758A.pdf",
 "TD61-9183_XGMC-2116_XGMC-2016組合対応表.pdf": "XGMC-2116・XGMC-2016_製品組合せ対応表_TD61-9183.pdf",
 "【APRESIA Systems】小型10Gメディアコンバータ紹介_TOKAI様.pdf": "小型10Gメディアコンバータ紹介(APRESIA Systems).pdf",
 "Specification_for_H-DW-CFP2／ACO_SP61-90617A.pdf": "H-DW-CFP2／ACO_標準仕様書_SP61-90617A.pdf", "Specification_for_H-DW-CFP2／DCO_SP61-90763.pdf": "H-DW-CFP2／DCO_標準仕様書_SP61-90763.pdf",
 "Specification_for_OPL-3008DW-A,B_SP61-90463E.pdf": "OPL-3008DW-A,B_標準仕様書_SP61-90463E.pdf", "Specification_for_OPL-3016DW-A,B_SP61-90464D.pdf": "OPL-3016DW-A,B_標準仕様書_SP61-90464D.pdf",
 "Specification_for_OPL-3104DW-A,B_SP61-90553C.pdf": "OPL-3104DW-A,B_標準仕様書_SP61-90553C.pdf",
 "Specification_for_H-BX120-SFP-x_SP61-90527A.pdf": "H-BX120-SFP-x_標準仕様書_SP61-90527A.pdf", "Specification_for_H-BX80A-SFP-x_SP61-90727.pdf": "H-BX80A-SFP-x_標準仕様書_SP61-90727.pdf",
 "Specification_for_H-DW-SFP-A-XX_SP61-90597A.pdf": "H-DW-SFP-A-XX_標準仕様書_SP61-90597A.pdf",
}
KEEP = re.compile(r"\.xlsx?$|【TOKAI様】|^GM100|^GM3200[-&]|^ME100-|^ME100R|^ME3200|^FTLX|^QSFP28-100G")   # 原本の名前のまま使うもの
def new_name(old):
    if old in MANUAL: return MANUAL[old]
    if KEEP.search(old): return old
    m = NUM.search(old); kind = next((k for k, p in KIND if re.search(p, old)), None)
    v = re.search(r"Ver\.?\s*(\d+\.\d+(?:\.\d+)?)", old)
    base = re.sub(r"-?Ver\.?\s*[\d.]+", "", re.sub(r"\.pdf$", "", old))
    toks = [t for t in base.split("_") if re.match(r"^(XGMC|CGMC|XGML|CGML|GMC|X2L|XGAL|OPL|OPX|PSU|H-|A-)", t)]
    if not (m and kind and toks): return old
    model = toks[0]
    return "%s_%s%s_%s61-%s%s.pdf" % (model, kind, "_Ver.%s" % v.group(1) if v else "", m.group(1), m.group(2), m.group(3))
