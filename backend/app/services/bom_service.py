"""Flexible BOM (EBOM/MBOM/SBOM), TechMentor V04 sync, Change Impact BFS, and ECR/ECO/ECN service."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpEcoChangeOrder,
    ErpItem,
    ErpPlmSyncOutbox,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpStockLot,
    ErpWorkOrder,
    ErpWorkflowCase,
    User,
)
from app.services.plm_bridge_service import enqueue_outbox_event, get_or_create_binding
from app.services.workflow_service import canonical_hash, create_workflow_case


def compute_baseline_hash(occurrences: list[dict[str, Any]]) -> str:
    canonical = sorted(
        [
            {
                "occurrenceKey": str(o.get("occurrenceKey") or ""),
                "parentKey": str(o.get("parentKey") or ""),
                "childItemCode": str(o.get("childItemCode") or ""),
                "positionNo": int(o.get("positionNo") or 10),
                "quantity": round(float(o.get("quantity") or 0.0), 6),
                "unit": str(o.get("unit") or "EA"),
                "shareNumerator": int(o.get("shareNumerator") or 1),
                "shareDenominator": int(o.get("shareDenominator") or 1),
                "isViewOnly": bool(o.get("isViewOnly")),
            }
            for o in occurrences
        ],
        key=lambda x: (x["parentKey"], x["positionNo"], x["childItemCode"], x["occurrenceKey"]),
    )
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def serialize_occurrence(occ: ErpBomOccurrence, item_map: dict[str, ErpItem] | None = None) -> dict[str, Any]:
    it = item_map.get(occ.child_item_code) if item_map else None
    share_den = max(1, int(occ.share_denominator or 1))
    share_num = int(occ.share_numerator or 1)
    eff_qty = round(float(occ.quantity) * (share_num / share_den), 6)
    unit_cost = float(occ.unit_cost_snapshot or (it.standard_cost if it else 0.0))
    return {
        "id": occ.id,
        "baselineId": occ.baseline_id,
        "occurrenceKey": occ.occurrence_key,
        "parentKey": occ.parent_key or "",
        "childItemCode": occ.child_item_code,
        "childItemName": occ.child_item_name or (it.name if it else occ.child_item_code),
        "itemType": it.item_type if it else "RAW",
        "positionNo": int(occ.position_no),
        "quantity": float(occ.quantity),
        "effectiveQty": eff_qty,
        "unit": occ.unit,
        "shareNumerator": share_num,
        "shareDenominator": share_den,
        "isViewOnly": bool(occ.is_view_only),
        "viewOnlyReason": occ.view_only_reason,
        "sourceOccurrenceKey": occ.source_occurrence_key,
        "unitCost": unit_cost,
        "extendedCost": round(eff_qty * unit_cost, 2),
    }


def serialize_baseline(b: ErpBomBaseline) -> dict[str, Any]:
    return {
        "id": b.id,
        "productItemCode": b.product_item_code,
        "productName": b.product_name,
        "viewKind": b.view_kind,
        "variantKey": b.variant_key,
        "baselineLabel": b.baseline_label,
        "sourceBaselineId": b.source_baseline_id or "",
        "sourceHash": b.source_hash,
        "parentSourceHash": getattr(b, "parent_source_hash", "") or "",
        "isStale": bool(getattr(b, "is_stale", False)),
        "state": b.state,
        "effectivityType": b.effectivity_type,
        "effectiveFrom": b.effective_from,
        "serialFromNo": b.serial_from_no,
        "serialToNo": b.serial_to_no,
        "effectivityLots": list(b.effectivity_lots_json or []),
        "techmentorBaselineId": b.techmentor_baseline_id,
        "version": int(b.version),
        "createdAt": b.created_at.isoformat() if b.created_at else "",
    }


def compute_baseline_rollup(db: Session, baseline_id: str) -> dict[str, Any]:
    baseline = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == baseline_id).first()
    if not baseline:
        raise ValueError("BOM 베이스라인을 찾을 수 없습니다.")

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    occs = (
        db.query(ErpBomOccurrence)
        .filter(ErpBomOccurrence.baseline_id == baseline_id)
        .order_by(ErpBomOccurrence.position_no.asc(), ErpBomOccurrence.child_item_code.asc())
        .all()
    )
    ser_occs = [serialize_occurrence(o, item_map) for o in occs]
    by_parent: dict[str, list[dict[str, Any]]] = {}
    for s in ser_occs:
        by_parent.setdefault(s["parentKey"], []).append(s)

    tree_rows: list[dict[str, Any]] = []
    rollup_map: dict[str, dict[str, Any]] = {}
    visited_keys: set[str] = set()

    def walk(parent_key: str, depth: int, parent_mult: float) -> None:
        for node in by_parent.get(parent_key, []):
            okey = node["occurrenceKey"]
            if okey in visited_keys:
                continue
            visited_keys.add(okey)
            children = by_parent.get(okey, [])
            cum_qty = round(parent_mult * node["effectiveQty"], 6)
            # Standard cost rollup uses leaf components + view-only additions to avoid double-counting semi-assemblies when children exist
            is_leaf = len(children) == 0
            row_cost = round(cum_qty * node["unitCost"], 2) if is_leaf else 0.0
            tree_rows.append(
                {
                    **node,
                    "depth": depth,
                    "hasChildren": not is_leaf,
                    "cumulativeQty": cum_qty,
                    "rollupCost": row_cost,
                }
            )
            if is_leaf:
                r = rollup_map.setdefault(
                    node["childItemCode"],
                    {
                        "itemCode": node["childItemCode"],
                        "itemName": node["childItemName"],
                        "unit": node["unit"],
                        "totalQuantity": 0.0,
                        "unitCost": node["unitCost"],
                        "totalCost": 0.0,
                        "isViewOnly": node["isViewOnly"],
                    },
                )
                r["totalQuantity"] = round(r["totalQuantity"] + cum_qty, 6)
                r["totalCost"] = round(r["totalCost"] + row_cost, 2)
            else:
                walk(okey, depth + 1, cum_qty)

    walk("", 0, 1.0)
    total_cost = round(sum(r["totalCost"] for r in rollup_map.values()), 2)
    return {
        "baseline": serialize_baseline(baseline),
        "tree": tree_rows,
        "rollup": sorted(rollup_map.values(), key=lambda x: x["itemCode"]),
        "totalStandardCost": total_cost,
    }


def check_effectivity_overlap(
    db: Session,
    *,
    product_item_code: str,
    view_kind: str,
    serial_from: int | None,
    serial_to: int | None,
    lots: list[str] | None,
    exclude_baseline_id: str = "",
    policy: str = "WARN",
) -> list[str]:
    if serial_from is not None and serial_to is not None and serial_from > serial_to:
        raise ValueError("시리얼 유효 구간 시작 번호(serialFromNo)가 종료 번호보다 클 수 없습니다.")

    candidates = (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == product_item_code,
            ErpBomBaseline.view_kind == view_kind,
            ErpBomBaseline.state != "SUPERSEDED",
        )
        .all()
    )
    req_lots = {str(x).strip() for x in (lots or []) if str(x).strip()}
    overlaps: list[str] = []

    for c in candidates:
        if exclude_baseline_id and c.id == exclude_baseline_id:
            continue
        if serial_from is not None and serial_to is not None and c.serial_from_no is not None and c.serial_to_no is not None:
            if not (serial_to < c.serial_from_no or serial_from > c.serial_to_no):
                overlaps.append(
                    f"{c.baseline_label} 시리얼({c.serial_from_no}~{c.serial_to_no})과 {serial_from}~{serial_to} 구간 중복"
                )
        c_lots = {str(x).strip() for x in (c.effectivity_lots_json or []) if str(x).strip()}
        common_lots = sorted(req_lots & c_lots)
        if common_lots:
            overlaps.append(f"{c.baseline_label} Lot({', '.join(common_lots)}) 중복")

    if overlaps and policy.upper() == "REJECT":
        raise ValueError("유효성(Unit/Lot Effectivity) 구간이 기존 베이스라인과 충돌합니다: " + "; ".join(overlaps))
    return overlaps


def create_bom_baseline(db: Session, payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    product_code = str(payload.get("productItemCode") or "").strip().upper()
    if not product_code:
        raise ValueError("대상 품목코드(productItemCode)를 입력하세요.")
    item = db.query(ErpItem).filter(ErpItem.item_code == product_code).first()
    product_name = str(payload.get("productName") or (item.name if item else product_code)).strip()
    view_kind = str(payload.get("viewKind") or "EBOM").strip().upper()
    if view_kind not in {"EBOM", "MBOM", "SBOM"}:
        raise ValueError("viewKind는 EBOM, MBOM, SBOM 중 하나여야 합니다.")
    variant_key = str(payload.get("variantKey") or "STANDARD").strip()
    label = str(payload.get("baselineLabel") or "Rev.A").strip()
    eff_type = str(payload.get("effectivityType") or "DATE").strip().upper()
    s_from = payload.get("serialFromNo")
    s_to = payload.get("serialToNo")
    lots = [str(x).strip() for x in (payload.get("effectivityLots") or []) if str(x).strip()]
    policy = str(payload.get("overlapPolicy") or "WARN").strip().upper()

    warnings = check_effectivity_overlap(
        db,
        product_item_code=product_code,
        view_kind=view_kind,
        serial_from=s_from,
        serial_to=s_to,
        lots=lots,
        policy=policy,
    )

    occ_inputs = list(payload.get("occurrences") or [])
    if not occ_inputs:
        raise ValueError("최소 1개 이상의 BOM 구성 품목(occurrences)이 필요합니다.")

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    b_id = str(uuid4())
    norm_occs: list[dict[str, Any]] = []
    for idx, raw in enumerate(occ_inputs):
        c_code = str(raw.get("childItemCode") or "").strip().upper()
        if not c_code:
            continue
        if c_code == product_code:
            raise ValueError(f"BOM 순환 참조 오류: '{c_code}'는 자기 자신을 하위 품목으로 가질 수 없습니다.")
        it = item_map.get(c_code)
        okey = str(raw.get("occurrenceKey") or f"{b_id[:8]}-{idx+1:03d}")
        pkey = str(raw.get("parentKey") or "").strip() or None
        if pkey == okey:
            raise ValueError(f"BOM 순환 참조 오류: occurrenceKey '{okey}'가 자기 자신을 상위 노드로 참조합니다.")
        norm_occs.append(
            {
                "occurrenceKey": okey,
                "parentKey": pkey,
                "childItemCode": c_code,
                "childItemName": str(raw.get("childItemName") or (it.name if it else c_code)),
                "positionNo": int(raw.get("positionNo") or ((idx + 1) * 10)),
                "quantity": float(raw.get("quantity") or 1.0),
                "unit": str(raw.get("unit") or (it.uom if it else "EA")),
                "shareNumerator": int(raw.get("shareNumerator") or 1),
                "shareDenominator": max(1, int(raw.get("shareDenominator") or 1)),
                "isViewOnly": bool(raw.get("isViewOnly")),
                "viewOnlyReason": str(raw.get("viewOnlyReason") or ""),
                "sourceOccurrenceKey": str(raw.get("sourceOccurrenceKey") or ""),
                "unitCostSnapshot": float(raw.get("unitCostSnapshot") or (it.standard_cost if it else 0.0)),
            }
        )

    # Check occurrence parentKey graph cycles
    parent_by_key = {o["occurrenceKey"]: o["parentKey"] for o in norm_occs}
    for o in norm_occs:
        seen_k: set[str] = {o["occurrenceKey"]}
        cur_p = o["parentKey"]
        while cur_p:
            if cur_p in seen_k:
                raise ValueError(f"BOM 순환 참조(Cycle)가 감지되었습니다: {cur_p}")
            seen_k.add(cur_p)
            cur_p = parent_by_key.get(cur_p)

    b_hash = compute_baseline_hash(norm_occs)
    baseline = ErpBomBaseline(
        id=b_id,
        product_item_code=product_code,
        product_name=product_name,
        view_kind=view_kind,
        variant_key=variant_key,
        baseline_label=label,
        source_baseline_id=str(payload.get("sourceBaselineId") or "") or None,
        source_hash=b_hash,
        state=str(payload.get("state") or "DRAFT").upper(),
        effectivity_type=eff_type,
        effective_from=str(payload.get("effectiveFrom") or datetime.now(timezone.utc).date().isoformat()),
        serial_from_no=s_from,
        serial_to_no=s_to,
        effectivity_lots_json=lots,
        techmentor_baseline_id=str(payload.get("techmentorBaselineId") or ""),
        version=1,
    )
    db.add(baseline)
    for o in norm_occs:
        db.add(
            ErpBomOccurrence(
                id=str(uuid4()),
                baseline_id=b_id,
                occurrence_key=o["occurrenceKey"],
                parent_key=o["parentKey"],
                child_item_code=o["childItemCode"],
                child_item_name=o["childItemName"],
                position_no=o["positionNo"],
                quantity=o["quantity"],
                unit=o["unit"],
                share_numerator=o["shareNumerator"],
                share_denominator=o["shareDenominator"],
                is_view_only=o["isViewOnly"],
                view_only_reason=o["viewOnlyReason"],
                source_occurrence_key=o["sourceOccurrenceKey"],
                unit_cost_snapshot=o["unitCostSnapshot"],
            )
        )
    db.commit()
    return compute_baseline_rollup(db, b_id), warnings


def derive_view_baseline(
    db: Session,
    *,
    source_baseline_id: str,
    view_kind: str,
    variant_key: str,
    baseline_label: str,
    view_only_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    vk = view_kind.strip().upper()
    if vk not in {"MBOM", "SBOM"}:
        raise ValueError("파생(Derive) 대상 뷰는 MBOM 또는 SBOM 이어야 합니다.")
    src = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == source_baseline_id).first()
    if not src:
        raise ValueError("원본 E-BOM 베이스라인을 찾을 수 없습니다.")

    src_occs = (
        db.query(ErpBomOccurrence)
        .filter(ErpBomOccurrence.baseline_id == src.id)
        .order_by(ErpBomOccurrence.position_no.asc())
        .all()
    )
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    new_id = str(uuid4())
    key_remap = {
        o.occurrence_key: f"{new_id[:6]}-{idx+1:04d}-{o.occurrence_key[-6:]}"
        for idx, o in enumerate(src_occs)
    }

    new_occ_dicts: list[dict[str, Any]] = []
    for o in src_occs:
        new_occ_dicts.append(
            {
                "occurrenceKey": key_remap[o.occurrence_key],
                "parentKey": key_remap.get(o.parent_key) if o.parent_key else None,
                "childItemCode": o.child_item_code,
                "childItemName": o.child_item_name,
                "positionNo": o.position_no,
                "quantity": float(o.quantity),
                "unit": o.unit,
                "shareNumerator": int(o.share_numerator or 1),
                "shareDenominator": max(1, int(o.share_denominator or 1)),
                "isViewOnly": bool(o.is_view_only),
                "viewOnlyReason": o.view_only_reason,
                "sourceOccurrenceKey": o.occurrence_key,
                "unitCostSnapshot": float(o.unit_cost_snapshot),
            }
        )

    max_pos = max([d["positionNo"] for d in new_occ_dicts], default=0)
    for idx, vo in enumerate(view_only_items or []):
        c_code = str(vo.get("childItemCode") or "").strip().upper()
        if not c_code:
            continue
        it = item_map.get(c_code)
        max_pos += 10
        new_occ_dicts.append(
            {
                "occurrenceKey": f"{new_id[:6]}-VO-{idx+1:03d}",
                "parentKey": None,
                "childItemCode": c_code,
                "childItemName": str(vo.get("childItemName") or (it.name if it else c_code)),
                "positionNo": max_pos,
                "quantity": float(vo.get("quantity") or 1.0),
                "unit": str(vo.get("unit") or (it.uom if it else "EA")),
                "shareNumerator": 1,
                "shareDenominator": 1,
                "isViewOnly": True,
                "viewOnlyReason": str(vo.get("viewOnlyReason") or ("제조 포장·소모품" if vk == "MBOM" else "현장 AS 서비스 키트")),
                "sourceOccurrenceKey": "",
                "unitCostSnapshot": float(vo.get("unitCostSnapshot") or (it.standard_cost if it else 0.0)),
            }
        )

    derived_hash = compute_baseline_hash(new_occ_dicts)
    vk_variant = variant_key.strip() or f"{vk}-STD"
    for prev in (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == src.product_item_code,
            ErpBomBaseline.view_kind == vk,
            ErpBomBaseline.variant_key == vk_variant,
            ErpBomBaseline.state == "RELEASED",
        )
        .all()
    ):
        prev.state = "SUPERSEDED"

    derived = ErpBomBaseline(
        id=new_id,
        product_item_code=src.product_item_code,
        product_name=src.product_name,
        view_kind=vk,
        variant_key=vk_variant,
        baseline_label=baseline_label.strip() or f"{src.baseline_label}-{vk}",
        source_baseline_id=src.id,
        source_hash=derived_hash,
        parent_source_hash=src.source_hash or "",
        is_stale=False,
        state="RELEASED",
        effectivity_type=src.effectivity_type,
        effective_from=src.effective_from,
        serial_from_no=src.serial_from_no,
        serial_to_no=src.serial_to_no,
        effectivity_lots_json=list(src.effectivity_lots_json or []),
        techmentor_baseline_id="",
        version=1,
    )
    db.add(derived)
    for d in new_occ_dicts:
        db.add(
            ErpBomOccurrence(
                id=str(uuid4()),
                baseline_id=new_id,
                occurrence_key=d["occurrenceKey"],
                parent_key=d["parentKey"],
                child_item_code=d["childItemCode"],
                child_item_name=d["childItemName"],
                position_no=d["positionNo"],
                quantity=d["quantity"],
                unit=d["unit"],
                share_numerator=d["shareNumerator"],
                share_denominator=d["shareDenominator"],
                is_view_only=d["isViewOnly"],
                view_only_reason=d["viewOnlyReason"],
                source_occurrence_key=d["sourceOccurrenceKey"],
                unit_cost_snapshot=d["unitCostSnapshot"],
            )
        )
    db.commit()
    return compute_baseline_rollup(db, new_id)


def compare_baselines(db: Session, left_id: str, right_id: str) -> dict[str, Any]:
    left = compute_baseline_rollup(db, left_id)
    right = compute_baseline_rollup(db, right_id)

    left_map = {r["itemCode"]: r for r in left["rollup"]}
    right_map = {r["itemCode"]: r for r in right["rollup"]}
    all_codes = sorted(set(left_map.keys()) | set(right_map.keys()))

    diffs: list[dict[str, Any]] = []
    for code in all_codes:
        l_row = left_map.get(code)
        r_row = right_map.get(code)
        if not l_row and r_row:
            diffs.append(
                {
                    "itemCode": code,
                    "itemName": r_row["itemName"],
                    "changeType": "ADDED",
                    "leftQty": 0.0,
                    "rightQty": r_row["totalQuantity"],
                    "leftCost": 0.0,
                    "rightCost": r_row["totalCost"],
                    "costDelta": r_row["totalCost"],
                }
            )
        elif l_row and not r_row:
            diffs.append(
                {
                    "itemCode": code,
                    "itemName": l_row["itemName"],
                    "changeType": "REMOVED",
                    "leftQty": l_row["totalQuantity"],
                    "rightQty": 0.0,
                    "leftCost": l_row["totalCost"],
                    "rightCost": 0.0,
                    "costDelta": -l_row["totalCost"],
                }
            )
        elif l_row and r_row:
            qty_diff = round(r_row["totalQuantity"] - l_row["totalQuantity"], 6)
            cost_diff = round(r_row["totalCost"] - l_row["totalCost"], 2)
            if abs(qty_diff) > 1e-6 or abs(cost_diff) > 0.01:
                diffs.append(
                    {
                        "itemCode": code,
                        "itemName": r_row["itemName"],
                        "changeType": "MODIFIED",
                        "leftQty": l_row["totalQuantity"],
                        "rightQty": r_row["totalQuantity"],
                        "leftCost": l_row["totalCost"],
                        "rightCost": r_row["totalCost"],
                        "costDelta": cost_diff,
                    }
                )

    return {
        "left": left["baseline"],
        "right": right["baseline"],
        "leftTotalCost": left["totalStandardCost"],
        "rightTotalCost": right["totalStandardCost"],
        "costDeltaKrw": round(right["totalStandardCost"] - left["totalStandardCost"], 2),
        "diffs": diffs,
    }


def run_change_impact(
    db: Session,
    *,
    target_item_code: str,
    from_baseline_id: str = "",
    to_baseline_id: str = "",
) -> dict[str, Any]:
    code = target_item_code.strip().upper()
    if not code:
        raise ValueError("영향도 분석 대상 품목코드를 입력하세요.")

    baselines = {b.id: b for b in db.query(ErpBomBaseline).all()}
    all_occs = db.query(ErpBomOccurrence).all()
    impact_rows: list[dict[str, Any]] = []

    # 1. BFS Where-Used across BOM baselines (up to depth 5)
    direct_baseline_ids = {o.baseline_id for o in all_occs if o.child_item_code == code}
    seen_baselines: set[str] = set()
    frontier: list[tuple[str, int, str]] = [(bid, 1, "PARENT_USE") for bid in sorted(direct_baseline_ids)]

    while frontier:
        bid, depth, relation = frontier.pop(0)
        if bid in seen_baselines or depth > 5:
            continue
        seen_baselines.add(bid)
        b = baselines.get(bid)
        if not b:
            continue
        impact_rows.append(
            {
                "itemKind": b.view_kind,
                "relation": relation,
                "depth": depth,
                "refCode": f"{b.product_item_code} ({b.baseline_label})",
                "refId": b.id,
                "title": b.product_name,
                "qty": 0,
                "exposureKrw": 0,
                "action": "REVISE" if b.view_kind == "EBOM" else "REVIEW",
                "note": f"{b.effectivity_type} 유효성 ({b.effective_from or f'{b.serial_from_no}~{b.serial_to_no}'})",
            }
        )
        # Follow derived views (MBOM / SBOM ViewLink)
        for cand in baselines.values():
            if cand.source_baseline_id == b.id and cand.id not in seen_baselines:
                frontier.append((cand.id, depth + 1, "VIEW_LINK"))
        # Follow where parent product itself is mounted as a child in higher-level assemblies
        for occ in all_occs:
            if occ.child_item_code == b.product_item_code and occ.baseline_id not in seen_baselines:
                frontier.append((occ.baseline_id, depth + 1, "PARENT_USE"))

    # 2. Current Inventory Stock Exposure
    lots = db.query(ErpStockLot).filter(ErpStockLot.item_code == code, ErpStockLot.qty_on_hand > 0).all()
    total_stock_qty = sum(float(l.qty_on_hand) for l in lots)
    total_stock_val = round(sum(float(l.qty_on_hand) * float(l.unit_cost) for l in lots), 2)
    if total_stock_qty > 0:
        impact_rows.append(
            {
                "itemKind": "INVENTORY",
                "relation": "STOCK_ON_HAND",
                "depth": 0,
                "refCode": code,
                "refId": f"{len(lots)} Lots",
                "title": f"보유 재고 {total_stock_qty:g}개 ({len(lots)}개 Lot)",
                "qty": total_stock_qty,
                "exposureKrw": total_stock_val,
                "action": "SUBSTITUTE" if total_stock_val > 0 else "NONE",
                "note": "Use-Up(소진 후 전환) 또는 재작업/폐기 판단 필요",
            }
        )

    # 3. Open Purchase Order Exposure
    open_po_rows = (
        db.query(ErpPurchaseOrderLine, ErpPurchaseOrder)
        .join(ErpPurchaseOrder, ErpPurchaseOrderLine.po_id == ErpPurchaseOrder.id)
        .filter(
            ErpPurchaseOrderLine.item_code == code,
            ErpPurchaseOrder.state.in_(["DRAFT", "ISSUED", "PARTIAL_RECEIVED"]),
        )
        .all()
    )
    for line, po in open_po_rows:
        rem_qty = max(0.0, float(line.qty_ordered) - float(line.qty_received))
        rem_val = round(rem_qty * float(line.unit_price) * float(po.exchange_rate or 1.0), 2)
        if rem_qty > 0:
            impact_rows.append(
                {
                    "itemKind": "OPEN_PO",
                    "relation": "OPEN_PURCHASE_ORDER",
                    "depth": 0,
                    "refCode": po.po_no,
                    "refId": po.id,
                    "title": f"{po.partner_name} 미입고 발주 잔량 {rem_qty:g}{line.uom}",
                    "qty": rem_qty,
                    "exposureKrw": rem_val,
                    "action": "REVIEW",
                    "note": f"납기 {po.expected_date} · 발주 변경/취소 협의 필요",
                }
            )

    cost_delta = 0.0
    if from_baseline_id and to_baseline_id:
        diff = compare_baselines(db, from_baseline_id, to_baseline_id)
        cost_delta = diff["costDeltaKrw"]

    return {
        "targetItemCode": code,
        "impactCount": len(impact_rows),
        "stockQty": total_stock_qty,
        "stockExposureKrw": total_stock_val,
        "openPoExposureKrw": round(sum(r["exposureKrw"] for r in impact_rows if r["itemKind"] == "OPEN_PO"), 2),
        "estCostDeltaKrw": cost_delta,
        "rows": impact_rows,
    }


def serialize_eco(eco: ErpEcoChangeOrder) -> dict[str, Any]:
    return {
        "id": eco.id,
        "ecoNo": eco.eco_no,
        "changeKind": eco.change_kind,
        "title": eco.title,
        "reason": eco.reason,
        "targetItemCode": eco.target_item_code,
        "fromBaselineId": eco.from_baseline_id,
        "toBaselineId": eco.to_baseline_id,
        "disposition": eco.disposition,
        "effectivityMode": eco.effectivity_mode,
        "effectivityValue": eco.effectivity_value,
        "estCostDeltaKrw": float(eco.est_cost_delta_krw),
        "impactRows": list(eco.impact_rows_json or []),
        "workflowCaseId": eco.workflow_case_id,
        "techmentorPackageId": eco.techmentor_package_id,
        "sourceNcrId": getattr(eco, "source_ncr_id", "") or "",
        "parentEcrId": getattr(eco, "parent_ecr_id", "") or "",
        "techmentorRevision": getattr(eco, "techmentor_revision", "") or "",
        "rowVersion": int(getattr(eco, "row_version", 1) or 1),
        "state": eco.state,
        "createdBy": eco.created_by,
        "createdAt": eco.created_at.isoformat() if eco.created_at else "",
    }


def create_eco_order(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    kind = str(payload.get("changeKind") or "ECO").strip().upper()
    if kind not in {"ECR", "ECO", "ECN"}:
        raise ValueError("changeKind는 ECR, ECO, ECN 중 하나여야 합니다.")
    title = str(payload.get("title") or "").strip()
    target_code = str(payload.get("targetItemCode") or "").strip().upper()
    if not title or not target_code:
        raise ValueError("설계변경 제목과 대상 품목코드를 입력하세요.")

    from_id = str(payload.get("fromBaselineId") or "").strip()
    to_id = str(payload.get("toBaselineId") or "").strip()
    impact = run_change_impact(
        db,
        target_item_code=target_code,
        from_baseline_id=from_id,
        to_baseline_id=to_id,
    )

    from app.services.erp_crud_service import next_doc_no

    eco_no = next_doc_no(db, ErpEcoChangeOrder, ErpEcoChangeOrder.eco_no, kind)

    bp_map = {"ECR": "ENG-01", "ECO": "ENG-02", "ECN": "ENG-03"}
    wf_case = create_workflow_case(
        db=db,
        blueprint_code=bp_map[kind],
        title=f"[{eco_no}] {title}",
        author=actor,
        body=str(payload.get("reason") or f"{target_code} 설계변경 영향도({impact['impactCount']}건) 검토"),
        facts={
            "ecoNo": eco_no,
            "targetItemCode": target_code,
            "disposition": str(payload.get("disposition") or "USE_UP"),
            "stockExposureKrw": impact["stockExposureKrw"],
            "estCostDeltaKrw": impact["estCostDeltaKrw"],
        },
        priority="HIGH" if impact["stockExposureKrw"] > 0 else "NORMAL",
        external_source="TECHMENTOR" if payload.get("techmentorPackageId") else "",
        external_case_id=str(payload.get("techmentorPackageId") or ""),
        manifest_hash=canonical_hash({"ecoNo": eco_no, "target": target_code}),
    )

    eco = ErpEcoChangeOrder(
        id=str(uuid4()),
        eco_no=eco_no,
        change_kind=kind,
        title=title,
        reason=str(payload.get("reason") or ""),
        target_item_code=target_code,
        from_baseline_id=from_id,
        to_baseline_id=to_id,
        disposition=str(payload.get("disposition") or "USE_UP").upper(),
        effectivity_mode=str(payload.get("effectivityMode") or "DATE").upper(),
        effectivity_value=str(payload.get("effectivityValue") or datetime.now(timezone.utc).date().isoformat()),
        est_cost_delta_krw=float(impact["estCostDeltaKrw"]),
        impact_rows_json=impact["rows"],
        workflow_case_id=wf_case.id,
        techmentor_package_id=str(payload.get("techmentorPackageId") or ""),
        source_ncr_id=str(payload.get("sourceNcrId") or ""),
        parent_ecr_id=str(payload.get("parentEcrId") or ""),
        techmentor_revision=str(payload.get("techmentorRevision") or ""),
        row_version=1,
        state="IN_REVIEW",
        created_by=actor.email,
    )
    db.add(eco)
    db.commit()
    db.refresh(eco)
    return serialize_eco(eco)


def release_eco_order(db: Session, eco_id: str, actor: User) -> dict[str, Any]:
    eco = db.query(ErpEcoChangeOrder).filter(ErpEcoChangeOrder.id == eco_id).first()
    if not eco:
        raise ValueError("설계변경(ECO) 문서를 찾을 수 없습니다.")
    if eco.workflow_case_id:
        wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == eco.workflow_case_id).first()
        if wf and wf.state in {"REWORK", "CANCELLED"}:
            raise ValueError(f"연결된 결재 워크플로우({wf.case_no})가 '{wf.state}' 상태이므로 ECO를 배포할 수 없습니다.")

    eco.state = "RELEASED"
    eco.row_version = int(getattr(eco, "row_version", 1) or 1) + 1
    if eco.to_baseline_id:
        to_b = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == eco.to_baseline_id).first()
        if to_b:
            to_b.state = "RELEASED"
            to_b.is_stale = False
            # Sync product item rev_label & rolled-up standard cost on ECO release
            prod_item = db.query(ErpItem).filter(ErpItem.item_code == to_b.product_item_code).first()
            if prod_item:
                prod_item.rev_label = to_b.baseline_label
    if eco.from_baseline_id and eco.from_baseline_id != eco.to_baseline_id:
        from_b = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == eco.from_baseline_id).first()
        if from_b:
            from_b.state = "SUPERSEDED"
        # Flag derived MBOM/SBOM baselines linked to the superseded E-BOM as stale
        for der_b in (
            db.query(ErpBomBaseline)
            .filter(
                ErpBomBaseline.source_baseline_id == eco.from_baseline_id,
                ErpBomBaseline.state == "RELEASED",
            )
            .all()
        ):
            der_b.is_stale = True
        # Flag open Work Orders pinned to the superseded BOM baseline as stale
        for wo in (
            db.query(ErpWorkOrder)
            .filter(
                ErpWorkOrder.bom_baseline_id == eco.from_baseline_id,
                ErpWorkOrder.state.notin_(["COMPLETED", "CANCELLED"]),
            )
            .all()
        ):
            wo.is_bom_stale = True

    binding = get_or_create_binding(db)
    enqueue_outbox_event(
        db,
        direction="OUTBOUND",
        event_type="ECO_RELEASED",
        entity_id=eco.id,
        manifest_hash=canonical_hash({"ecoNo": eco.eco_no, "state": "RELEASED"}),
        payload={
            "ecoNo": eco.eco_no,
            "changeKind": eco.change_kind,
            "targetItemCode": eco.target_item_code,
            "disposition": eco.disposition,
            "effectivityMode": eco.effectivity_mode,
            "effectivityValue": eco.effectivity_value,
            "releasedBy": actor.email,
            "scope": {
                "owner_tenant_id": binding.owner_tenant_id,
                "technical_field_id": binding.technical_field_id,
                "collection_id": binding.collection_id,
                "package_scope_key": binding.package_scope_key,
            },
        },
        state="PENDING",
    )
    db.commit()
    db.refresh(eco)
    return serialize_eco(eco)


def sync_bom_with_techmentor(
    db: Session,
    *,
    direction: str,
    baseline_id: str = "",
    incoming_payload: dict[str, Any] | None = None,
    actor_email: str = "system",
) -> dict[str, Any]:
    dir_norm = direction.strip().upper()
    binding = get_or_create_binding(db)

    if dir_norm == "OUTBOUND":
        data = compute_baseline_rollup(db, baseline_id)
        b = data["baseline"]
        tm_payload = {
            "scope": {
                "owner_tenant_id": binding.owner_tenant_id,
                "technical_field_id": binding.technical_field_id,
                "collection_id": binding.collection_id,
                "package_scope_key": binding.package_scope_key,
            },
            "productItemCode": b["productItemCode"],
            "viewKind": b["viewKind"],
            "variantKey": b["variantKey"],
            "baselineLabel": b["baselineLabel"],
            "sourceHash": b["sourceHash"],
            "occurrences": data["tree"],
            "totalStandardCost": data["totalStandardCost"],
            "pushedBy": actor_email,
        }
        ev = enqueue_outbox_event(
            db,
            direction="OUTBOUND",
            event_type="BOM_SYNC_PUSH",
            entity_id=b["id"],
            manifest_hash=b["sourceHash"],
            payload=tm_payload,
            state="PENDING",
        )
        binding.last_synced_at = datetime.now(timezone.utc)
        db.commit()
        return {"direction": "OUTBOUND", "outboxId": ev.id, "sourceHash": b["sourceHash"], "baseline": b}

    if dir_norm == "INBOUND":
        inc = incoming_payload or {}
        tm_id = str(inc.get("techmentorBaselineId") or "").strip() or str(uuid4())
        p_code = str(inc.get("productItemCode") or "").strip().upper()
        vk = str(inc.get("viewKind") or "EBOM").strip().upper()
        var_k = str(inc.get("variantKey") or "STANDARD").strip()

        # Pre-check idempotency by techmentorBaselineId & hash
        existing_same = (
            db.query(ErpBomBaseline)
            .filter(
                ErpBomBaseline.product_item_code == p_code,
                ErpBomBaseline.techmentor_baseline_id == tm_id,
                ErpBomBaseline.state == "RELEASED",
            )
            .order_by(ErpBomBaseline.created_at.desc())
            .first()
        )
        inc_occs = list(inc.get("occurrences") or [])
        item_map = {it.item_code: it for it in db.query(ErpItem).all()}
        preview_hash = compute_baseline_hash(
            [
                {
                    "occurrenceKey": str(o.get("occurrenceKey") or ""),
                    "parentKey": str(o.get("parentKey") or ""),
                    "childItemCode": str(o.get("childItemCode") or "").strip().upper(),
                    "positionNo": int(o.get("positionNo") or ((i + 1) * 10)),
                    "quantity": float(o.get("quantity") or 1.0),
                    "unit": str(o.get("unit") or (item_map[str(o.get("childItemCode") or "").strip().upper()].uom if str(o.get("childItemCode") or "").strip().upper() in item_map else "EA")),
                    "shareNumerator": int(o.get("shareNumerator") or 1),
                    "shareDenominator": max(1, int(o.get("shareDenominator") or 1)),
                    "isViewOnly": bool(o.get("isViewOnly")),
                }
                for i, o in enumerate(inc_occs)
                if str(o.get("childItemCode") or "").strip()
            ]
        )
        if existing_same and existing_same.source_hash == preview_hash and not inc_occs:
            bundle = compute_baseline_rollup(db, existing_same.id)
            return {"direction": "INBOUND", "alreadySynced": True, "warnings": [], "bundle": bundle}
        if existing_same and existing_same.techmentor_baseline_id == tm_id and str(inc.get("baselineLabel") or "") == existing_same.baseline_label and existing_same.source_hash:
            # Check child item + qty multiset equality even if occurrenceKeys were auto-generated
            ex_occs = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == existing_same.id).all()
            ex_sig = sorted((o.child_item_code, round(float(o.quantity or 0), 6)) for o in ex_occs)
            in_sig = sorted((str(o.get("childItemCode") or "").strip().upper(), round(float(o.get("quantity") or 1.0), 6)) for o in inc_occs if str(o.get("childItemCode") or "").strip())
            if ex_sig == in_sig:
                bundle = compute_baseline_rollup(db, existing_same.id)
                return {"direction": "INBOUND", "alreadySynced": True, "warnings": [], "bundle": bundle}

        # Supersede prior RELEASED baselines of the same product/view/variant before storing the synced baseline
        prior_released = (
            db.query(ErpBomBaseline)
            .filter(
                ErpBomBaseline.product_item_code == p_code,
                ErpBomBaseline.view_kind == vk,
                ErpBomBaseline.variant_key == var_k,
                ErpBomBaseline.state == "RELEASED",
            )
            .all()
        )
        prior_ids = [pr.id for pr in prior_released]
        for pr in prior_released:
            pr.state = "SUPERSEDED"

        baseline_bundle, warnings = create_bom_baseline(
            db,
            {
                "productItemCode": p_code,
                "productName": inc.get("productName", ""),
                "viewKind": vk,
                "variantKey": var_k,
                "baselineLabel": inc.get("baselineLabel", "TM-Sync"),
                "state": "RELEASED",
                "effectivityType": inc.get("effectivityType", "DATE"),
                "effectiveFrom": inc.get("effectiveFrom", datetime.now(timezone.utc).date().isoformat()),
                "serialFromNo": inc.get("serialFromNo"),
                "serialToNo": inc.get("serialToNo"),
                "effectivityLots": inc.get("effectivityLots", []),
                "techmentorBaselineId": tm_id,
                "occurrences": inc_occs,
                "overlapPolicy": inc.get("overlapPolicy", "WARN"),
            },
        )
        # Flag derived MBOM/SBOM & open WOs tied to superseded prior baselines as stale
        if prior_ids:
            for der_b in db.query(ErpBomBaseline).filter(ErpBomBaseline.source_baseline_id.in_(prior_ids), ErpBomBaseline.state == "RELEASED").all():
                der_b.is_stale = True
            for wo in db.query(ErpWorkOrder).filter(ErpWorkOrder.bom_baseline_id.in_(prior_ids), ErpWorkOrder.state.notin_(["COMPLETED", "CANCELLED"])).all():
                wo.is_bom_stale = True

        prod_item = db.query(ErpItem).filter(ErpItem.item_code == p_code).first()
        if prod_item:
            prod_item.rev_label = baseline_bundle["baseline"]["baselineLabel"]
            if inc.get("techmentorPartId"):
                prod_item.techmentor_part_id = str(inc["techmentorPartId"]).strip()

        ev = enqueue_outbox_event(
            db,
            direction="INBOUND",
            event_type="BOM_SYNC_PULL",
            entity_id=baseline_bundle["baseline"]["id"],
            manifest_hash=baseline_bundle["baseline"]["sourceHash"],
            payload=inc,
            state="ACKED",
        )
        binding.last_synced_at = datetime.now(timezone.utc)
        db.commit()
        return {"direction": "INBOUND", "alreadySynced": False, "outboxId": ev.id, "warnings": warnings, "bundle": baseline_bundle}

    raise ValueError("direction은 OUTBOUND 또는 INBOUND 이어야 합니다.")


def get_engineering_overview(db: Session) -> dict[str, Any]:
    baselines = (
        db.query(ErpBomBaseline)
        .order_by(ErpBomBaseline.product_item_code.asc(), ErpBomBaseline.created_at.desc())
        .all()
    )
    bundles = [compute_baseline_rollup(db, b.id) for b in baselines]
    ecos = [
        serialize_eco(e)
        for e in db.query(ErpEcoChangeOrder).order_by(ErpEcoChangeOrder.created_at.desc()).all()
    ]
    bom_sync_events = (
        db.query(ErpPlmSyncOutbox)
        .filter(ErpPlmSyncOutbox.event_type.in_(["BOM_SYNC_PUSH", "BOM_SYNC_PULL", "ECO_RELEASED"]))
        .order_by(ErpPlmSyncOutbox.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "baselines": bundles,
        "ecos": ecos,
        "syncEvents": [
            {
                "id": ev.id,
                "direction": ev.direction,
                "eventType": ev.event_type,
                "entityId": ev.entity_id,
                "manifestHash": ev.manifest_hash[:12],
                "state": ev.state,
                "createdAt": ev.created_at.isoformat() if ev.created_at else "",
            }
            for ev in bom_sync_events
        ],
    }
