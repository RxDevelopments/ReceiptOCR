# 開発指示書：ハイブリッド型レシートOCR APIサーバー

## 1. システム概要

本システムは、アップロードされたレシート画像から「店舗名」「合計金額」「購入日時」を自動で抽出し、構造化したJSONデータを返却するAPIサーバーです。

普段はミニPC（ローカル環境）のCPU・メモリ負荷を抑えて運用し、ローカルでの処理が遅延・限界に達した、あるいはエラーが発生した場合には、外部の無料枠クラウドAPI（Gemini API）へ動的に処理を逃がす（フォールバックする）堅牢な設計とします。

---

## 2. システムアーキテクチャ & ワークフロー

```
[クライアント (HTTP POST /api/v1/ocr)]
       │
       ▼
┌─────────────────── Mini PC (N100 / RAM 12GB) ───────────────────┐
│                                                                 │
│  ┌──────────────────────────┐                                   │
│  │    FastAPI Application   │                                   │
│  └──────────────────────────┘                                   │
│       │ (画像受信)                                              │
│       │                                                         │
│       ├─► [判定] システム負荷 or キュー待機数が閾値以下か？      │
│       │     │                                                   │
│       │     ├─► 【Yes: ローカル処理ルート】                     │
│       │     │   1. OpenCV で画像前処理（二値化・ノイズ除去）     │
│       │     │   2. PaddleOCR (CPU版) でテキスト・座標抽出        │
│       │     │   3. 自前ルールパーサー（正規表現等）でデータ化     │
│       │     │                                                   │
│       │     └─► 【No (またはローカル失敗): クラウド逃がしルート】 │
│       │         1. Google AI Studio (Gemini API) へ画像を転送   │
│       │         2. プロンプト指示により、直接構造化JSONを取得    │
│       │                                                         │
│       ▼                                                         │
│  [レスポンス (JSON形式)]                                         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘

```

---

## 3. 技術スタック・選定基準

サーバーの処理遅延を最小限にしつつ、N100の4コアCPUを効率的に回すため、非同期処理（AsyncIO）に対応した構成にします。

* **OS:** Linux（Ubuntu Server 24.04 LTS 等、Docker環境）
* **Webフレームワーク:** **FastAPI (Python 3.11+)**
* *選定理由:* 高速、非同期（`async/await`）対応、APIドキュメント（Swagger UI）の自動生成による開発効率向上。


* **ローカル画像処理:** **OpenCV (opencv-python-headless)**
* *選定理由:* メモリ消費を抑えるため、GUI非依存のheadless版を採用。


* **ローカルOCRエンジン:** **PaddleOCR (paddlepaddle-tiny)**
* *選定理由:* N100のCPU環境において、Tesseractより遥かに日本語レシートの認識精度が高く、動作が軽量なため。


* **クラウドフォールバックAPI:** **Google AI Studio (Gemini 1.5 Flash / 2.0 Flash)**
* *選定理由:* 無料枠（1分あたり15リクエスト等）があり、画像認識（マルチモーダル）と構造化出力（JSON Schema指定）を1つのAPIコールで完結できるため。



---

## 4. 機能要件・設計仕様

### 4.1 API エンドポイント

* **エンドポイント:** `POST /api/v1/ocr`
* **Content-Type:** `multipart/form-data`
* **リクエストボディ:**
* `file`: レシート画像ファイル（JPEG, PNG / 最大10MB）


* **レスポンス形式 (JSON):**
```json
{
  "status": "success",
  "processed_by": "local" | "cloud", 
  "data": {
    "store_name": "店舗名（不明時はnull）",
    "total_amount": 1280, // 数値型（カンマや円マークは除去）
    "transaction_date": "2026-07-15T12:34:56" // ISO 8601フォーマット
  }
}

```



### 4.2 ローカル/クラウド 自動判定ロジック（フォールバックフロー）

サーバーの堅牢性を担保するため、以下のステップで例外処理とフォールバックを実装します。

```python
try:
    # 1. サーバーリソースの事前チェック
    # (例: CPU使用率が 85% を超えている、または同時処理数が限界値を超えている場合)
    if is_server_overloaded():
        raise ResourceLimitError("Local server resource limit exceeded.")

    # 2. ローカルOCR処理の実行
    preprocessed_img = preprocess_image(image_bytes)
    raw_text = local_paddle_ocr(preprocessed_img)
    structured_data = parse_receipt_text(raw_text)
    
    # パース結果が著しく不完全な場合もエラーとして扱う
    if not is_valid_result(structured_data):
        raise ParsingError("Local parsing result is insufficient.")

    return build_response(processed_by="local", data=structured_data)

except (ResourceLimitError, OCRProcessingError, ParsingError) as e:
    # ローカル処理に失敗、あるいは負荷過多の場合は自動的にクラウド（Gemini）へフォールバック
    log_warning(f"Falling back to cloud API due to: {str(e)}")
    
    cloud_data = call_gemini_api(image_bytes)
    return build_response(processed_by="cloud", data=cloud_data)

```

---

## 5. 実装フェーズ（開発ロードマップ）

段階的にテストを行いながら実装を進めます。

### フェーズ1：クラウドベースの最小限API

* FastAPIの基本構成を作成する。
* Google AI StudioからAPIキーを取得し、環境変数（`.env`）に設定。
* アップロードされた画像をそのままGemini APIに投げ、構造化JSONで返却させるシンプルなエンドポイントを実装する（最速で動くプロトタイプの確保）。

### フェーズ2：ローカルOCRの組み込みと最適化

* Docker環境にPaddleOCR（CPU版）をセットアップする。
* OpenCVを用いて、画像のコントラスト調整、リサイズ、グレースケール化を行う前処理関数を実装。
* ローカルOCRで読み取ったテキストから「店舗名」「合計」「日付」を正規表現パターンで抽出するパーサーコードを書く。

### フェーズ3：フォールバック制御とエラーハンドリング

* `psutil` ライブラリ等を使用して、稼働中のCPU/メモリ負荷を監視するモジュールを作成。
* 「ローカル処理の失敗時」「負荷超過時」にクラウド処理（フェイルオーバー）へ移行するロジックを統合する。
* 各種例外処理を追加し、どんな画像が送られてきてもサーバーが `500 Internal Server Error` でクラッシュしない堅牢性を確保する。

---

## 6. 保守性・運用に関する注意点

* **APIキーの秘匿:**
Gemini API等の認証キーは、絶対にコード内に直接埋め込まず、必ず環境変数（`.env`ファイルなど）から読み込む構成にすること。
* **ログ設計:**
ローカルとクラウドのどちらで処理されたか、またローカルが失敗した原因（メモリ不足、パース失敗など）を追跡できるよう、標準出力・ログファイルに詳細なログを残す設計とすること。
* **ローカル処理のタイムアウト設定:**
N100のCPU負荷が一時的に跳ね上がって処理がフリーズするのを防ぐため、ローカルのOCR処理には必ずタイムアウト（例: 8秒以内）を設け、それを超過した場合は速やかにクラウド処理へ切り替える設計にすること。