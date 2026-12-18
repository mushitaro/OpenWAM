# Motion 引き継ぎ（Claude Code へ）

| | |
|---|---|
| 書いた日 | 2026-12-18 |
| 書いた | Claude（チャットのセッション。運営者の指示「Claude Code に引き継ぐので、引き継げる形に纏めて」） |
| 読む人 | Motion を作る Claude Code（Opus） |
| 状態 | 設計は `MOTION_DESIGN.md` 0.8（2026-12-18）。M0 は済み、D0〜D8 は全部決まった（§5）。M1 の殻ができた（§6）：TUNER の VANOS の作業は手元の `feat/develop` から切ったブランチ `claude/vanos-m1`、見積もりファイルの第 1 版は `OpenWAM-data/active/vanos_estimate_v1_20261218/`。`vanos-collector` は新しい記録を受けない形にした（デプロイは運営者が決める）。次は M2 |

この文書は入口。中身は設計書が持つ。ここに設計を写さない。

---

## 1. 一言で

Motion は、OpenWAM の計算が出した VANOS マップと `kf_rf_soll` を、車の λ フィードバックで確かめて表に戻し、外れた分でモデルを直すループ。車の側は **TUNER ACW の中の VANOS の作業**（タブ VANOS）、計算の側は運営者の PC。運営者（オーナー）が走り、スマホの音声チャットの AI と話しながら進める。書き込みは人が画面で押す。**MOTION** は別の物で、シミュレーター（`csl-sim-m.pages.dev`）の名前（D3）。

## 2. 読む順

1. この文書。
2. `CSL_Simulator/docs/MOTION_DESIGN.md`。先に §2（運営者が言ったこと・決めたこと）、§3.9（場面ごとの会話の流れ。運営者が求めた形の図）、§11（安全と作る順）、§13（確かめていないこと）。そのあと全部。§12 は決まった経緯の記録。
3. `CSL_Simulator/docs/MOTION_REVIEW_0.6_ANSWERS.md`（運営者のレビューへの回答。0.7 の直しの理由）。`MOTION_M0_INVENTORY.md` は D0 が決まる前の調査の記録。
4. 設計書 §0 の一覧（Skill `tsunagi-m` ほか、`AGENTS.md`、`STORAGE_POLICY.md`、`Source/LightVE/README.md` の先頭、`LIVE_VANOS_SWEEP_PROTOCOL.md`、TUNER・MONITORING・Matrix の手元のコード）。

## 3. どこに何があるか

| 何 | どこ |
|---|---|
| リポジトリ | `C:\Users\kazuh\OpenWAM`（master。GitHub は `mushitaro/OpenWAM`、公開） |
| 設計書と図 | `CSL_Simulator/docs/MOTION_DESIGN.md`、`CSL_Simulator/docs/motion/`（`*.mmd` が元、`*.png` は描いたもの。図は設計書の中にも Mermaid で入っている） |
| MOTION（シミュレーター）と、持ち込む種 | `CSL_Simulator/frontend`（ライブの記録、カム角の指令 `lib/sweep`・`ds2.ts`、事前準備の読み取り、練習用のリンク、走れた領域 `lib/motion/`）、`CSL_Simulator/backend`。カム角の指令と走れた領域は TUNER へ持ち込み、そのあと MOTION の車の画面を外す（設計書 §4.2） |
| 計算 | `Source/LightVE`（計算核 `light_ve.cpp`、`sweep.py`、`check_map.py`、`experiments/`）。引き継ぎは `README.md` の先頭 |
| データ置き場 | `C:\Users\kazuh\OpenWAM-data`（`STORAGE_POLICY.md`、`catalog.json`、`active/`） |
| 確定したセルと変更後の表の案 | `active/light_ve_map_proposal_decided_cells_20261217`（`cells.json`、`proposal.json`） |
| クロスの位置と 3100〜3500 rpm の角度の計算 | `active/light_ve_crosspipe_position_and_vanos_3100_3500_20261217` |
| 実車のログ（2026-07、4 本、2.35 Hz） | `active/app_data/telemetry/*.json` |
| TUNER | 手元 `C:\Users\kazuh\E46M3CSL_TuningTool`（GitHub `mushitaro/mss54hp-csl-convert-tuner`）。ACW 版の開発の幹は手元の `feat/develop`（履歴に VIN があるので GitHub には無い）。GitHub の `preview` は `npm run publish:preview` で作る写しで、クラウドのセッションから push しない。VANOS のコードは `feat/develop` に入れる |
| MONITORING | 手元 `E46M3-Diagnosis`（GitHub `mushitaro/E46M3-Monitoring`） |
| Matrix | 手元 `matrix-tsunagi`。中継は `bridge/`（公開のリポジトリには無い） |
| 開発の Skill とカタログ | 手元 `tsunagi-m`（プラグイン `tsunagi-m`） |

手元のチェックアウトの場所は、`CSL_Simulator/frontend/scripts/check-ported.mjs` が TUNER を `OpenWAM` の隣に探していることからの読み。違っていたら運営者に訊かずに探す。

## 4. 決まっていること（変えない）

設計書 §2 が正本。とくに外しやすいもの：

- 最後の書き込みは人がボタンを押す。AI の書き込み・フラッシュ・新しいケーブルの許可の道具は、どの層にも作らない。
- **先に走ってもらう。** 狙うセルを先に決めて走らせない。いつもの道の記録から、走れた領域と走り方の傾向を出し、今回できる検証を並べる。足りない所は督促せず、走れた領域の隣だけを提案する。
- 全開は同じ回転数で保てない。角度を固定すると、ほかの回転数で薄く・濃くなる。
- リファレンスは「純正の表」と「補正した表」の二つ。車で拾った値を「実測」として別に立てない。補正した表は増量（`rf_korr`）が入っていて高すぎる。
- 実験記録は上書きせず足す。結果のフォルダに、スクリプトと計算核の出力そのままを一緒に置く。
- コミットは master に、自分の変えた道だけを入れる。ブランチで文脈を切らない。チェックアウトにあるほかの人の未コミットの変更（`CSL_Simulator/backend` ほか）に触らない。push は運営者が決める。
- TUNER と同じ機能（接続、BIN とセッション、パッチの入・切、学習値のリセット、マニフェスト、フラッシュ、VE の記録と補正）が要る。作り直さない。
- アプリは公開する方向。

## 5. 決まったこと（運営者、2026-12-18）

D0〜D8 は全部決まった。中身と理由は設計書 §2・§12。

| | 何を決めたか | 決まった形 |
|---|---|---|
| D0 | TUNER の機能をどう持つか | TUNER ACW の中のタブの組 |
| D1 | 走行中のカム角の切り替えを誰が始めるか | 停車中に人が構えた計画の中でアプリが送り、ドライバーの声の「次へ」で AI が次の段へ進める。AI は角度を選ばない |
| D2 | カテゴリと、Matrix の道具の名前の頭 | 要らなくなった（`mapping_` のまま） |
| D3 | 名前と住所 | TUNER のタブは VANOS。MOTION はシミュレーター（`csl-sim-m.pages.dev`）の名前で、3D（CFD）とモデルの見える化から 1D モデルを作るアプリにする方向。車につなぐ画面は VANOS タブができたら外す |
| D4 | `kf_rf_soll` を TUNER のどこで書くか | ALPHA-N の合流点に足す |
| D5 | 記録の送り先 | TUNER の SYNC。`vanos-collector` は新しい記録を受けない形にする（消さない） |
| D6 | 誰が使えるか | 最初から全部を誰でも（ACW）。安全はアプリのコードと試験で守る |
| D7 | PC の計算を誰が起こすか | 運営者が PC のセッションに頼む |
| D8 | 見積もりファイルを持たない車をどうするか | 無くても小さい幅で探す |

訊くときは、一度に一つ、材料と一緒に、問いを最後の段落に一つだけ置く。

## 6. M1（殻はできた、2026-12-18）と次の仕事（M2）

| できたもの | どこ |
|---|---|
| VANOS の作業（機能 `vanos`、`experimental`。`MODE_TABS` は STARTUP・VANOS・LOG・CALIBRATION・CO-WORK、WRITE の行は無し） | TUNER `src/lib/features.ts` |
| 記録の形 `VANOS`（VE の組で、カムの RAM 読みを毎サンプル。ブロック 35 にバンク 1 のカム角は無い、設計書 §8.1） | TUNER `src/lib/log-engine/logProfile.ts` |
| VANOS のタブ（見積もりファイルを読み、版・sha・BIN との照合を出す。手順 0〜3 は空の状態） | TUNER `src/components/VanosPanel.tsx` |
| 見積もりファイルの読み取りと検査 | TUNER `src/lib/vanos/`（`estimate.ts`、`jsonSchema.ts`、Schema の写し）、`npm run verify:vanos` |
| Schema と書き出し | `Source/LightVE/estimate/` |
| 第 1 版 | `OpenWAM-data/active/vanos_estimate_v1_20261218/`（REPORT.md に中身と足りないもの） |
| `vanos-collector` を読むだけに | `CSL_Simulator/vanos-collector/`（POST・DELETE は 410。デプロイは運営者が決める） |

残り：途中の段の見積もり 520 点（第 2 版）。TUNER のブランチを `feat/develop` に入れるかは運営者が決める。

以下は M1 を始める前に書いたもの。


設計書 §11.2 の M1。始める前に揃えるもの：

| 着手の条件 | どこで |
|---|---|
| TUNER の `feat/develop` の手元のチェックアウト（クラウドの `preview` ではない） | 運営者の PC |
| `OpenWAM-data` の `proposal.json`・`cells.json`（見積もりファイルの第 1 版の元） | 運営者の PC |
| 設計書 0.7 の §4.1（作業とタブ）、§4.3（見積もりファイルの中身：角度の二つの単位、純正・確定案・途中の段、参考の候補、追えない移りの印） | このリポジトリ |

M1 の中身：TUNER の VANOS の作業の殻（`MODE_TABS` の行、機能 `vanos` を `experimental` で、`process: 'VANOS'` と記録の形、空の VANOS のタブ）と、見積もりファイル（JSON Schema、`Source/LightVE` から書き出すスクリプト、読む側の検査、版）。終わりの条件は設計書 §11.2。

車が要るもの（アイドルの四つの確認、設計書 §3.5）は M5 で、運営者が居るときに行う。

## 7. 確かめていないこと（持ち込まない）

設計書 §13 が正本。先に知っておくこと：

- カム角の直接指令は、この車でまだ通していない。
- 記録の周期 2.35 Hz は実測（ブロック 3・19・35）。`LIVE_VANOS_SWEEP_PROTOCOL.md` の「約 3.0 Hz」より遅い。M1 の VANOS の記録の形は 2.86 Hz の見込み（計算値）。
- 見積もりの大きさは信用できない所がある（1400〜2200 rpm、クロスパイプがあるときの排気の波）。向きと順番の手がかりとして使い、車で確かめた範囲だけ大きさを信じる。
- `rf_korr` がいまの車の BIN で効いているかは、文書と運営者の話が食い違っている。BIN から読む。
- 同じ設定を繰り返したときの走行どうしのばらつき。成績表の判定の幅はこれで決める（設計書 §9、M2）。
- 移植元のカム角の指令には、到達の判定と止め方に直す所がある（レビュー Q07・Q08）。そのまま写さない。

## 8. 運営者とのやり取りで守ること

運営者（和寛さん）がこの仕事の中で言ったこと。

- 答えは結論から。見出しと表で短く。ただし省略しすぎない（抜け穴が見えるように）。長すぎても読めない。
- DME の言葉を使う（マップ、軸、ブレークポイント、セル、行、相対開口）。**自分で作った呼び名を使わない。**「節点」「高い側・低い側」「証拠」は通じなかった。
- リポジトリ・データ置き場・関連プロジェクトに在ることを、訊く前に読む。寸法を測ってほしいと頼む前に、その寸法が何に効くかを計算して見せる。
- 承認が要るときは、問いを一つ、最後の段落に置く。
- 渡したアーティファクトを、断りなく更新しない。
- フロー図は、ユーザーの言葉・AI の答えと振る舞い・場所（ナビ／PC）を描く形（設計書 §3.9）。
- 日本語で。運営者は英語を話さない。

## 9. 次のセッションへ渡す言葉（例）

```
OpenWAM の Motion の M1 を進めてください。
最初に CSL_Simulator/docs/MOTION_HANDOVER.md を読み、そこに書いてある順に読んでください。
D0〜D8 は決まっています。訊き直さないでください。
M1（TUNER の VANOS の作業の殻と、見積もりファイル）を、TUNER は feat/develop で作り、
終わりの条件（設計書 §11.2）を通したら、短く報告してください。
```
