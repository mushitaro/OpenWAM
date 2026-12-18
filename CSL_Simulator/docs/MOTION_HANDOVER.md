# Motion 引き継ぎ（Claude Code へ）

| | |
|---|---|
| 書いた日 | 2026-12-18 |
| 書いた | Claude（チャットのセッション。運営者の指示「Claude Code に引き継ぐので、引き継げる形に纏めて」） |
| 読む人 | Motion を作る Claude Code（Opus） |
| 状態 | 設計は `MOTION_DESIGN.md` 0.9（2026-12-18）。M0・M1 は済み。M2（手順 0）・M5（手順 1）・M6（手順 2・3）はコードとシミュレータの試験まで済み（TUNER の手元の `feat/develop`、`d5c3f42`）。車ではまだ何も通していない。残りは §6 と設計書 §11.3。`vanos-collector` は新しい記録を受けない形にした（デプロイは運営者が決める） |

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
| D8 | シミュレーションのファイルを持たない車をどうするか | 無くても小さい幅で探す |

訊くときは、一度に一つ、材料と一緒に、問いを最後の段落に一つだけ置く。

## 6. できたもの（2026-12-18）と残り

TUNER のコードは手元の `feat/develop` にある（ブランチ `claude/vanos-m2` を早送りで入れた）。GitHub には push しない（履歴に VIN がある）。状態の正本は設計書 §11.3。

| 手順 | できたもの | どこ（TUNER） | 試験 |
|---|---|---|---|
| 殻（M1） | 機能 `vanos`、記録の形 `VANOS`、VANOS のタブ、シミュレーションのファイルの読み取り | `features.ts`、`logProfile.ts`、`VanosPanel.tsx`、`lib/vanos/estimate.ts` | `verify:vanos` |
| 0 BASELINE（M2） | セルごとの 3 段の数、走行を除く・戻す、今回できる検証の一覧 | `lib/vanos/baseline.ts`・`checks.ts`、`lib/motion/drivenRegion.ts`、`VanosBaseline.tsx` | `verify:vanos-baseline` |
| 1 CAM TEST（M5） | DS2 のカム角の指令と診断の終わり、計画の門、ランプ、到達と「戻った」、止める条件、三段の止め方、アイドルの確認 ①〜④、段ごとの空気の比 | `lib/dme-link/ds2.ts`、`lib/vanos/camCommand.ts`・`camController.ts`・`stepResult.ts`、`hooks/useCamTest.ts`、`VanosCamTest.tsx` | `verify:vanos-cam` |
| 2 CHANGE（M6） | マニフェストの VANOS の行、書く前の照合、「試験の前」「一つ前」 | `lib/vanos/change.ts`、`buildImage.ts` の `buildImageReport`、`composeVeGrid.ts` の種、`hooks/useVanosChange.ts`、`VanosChange.tsx`、`page.tsx` の書き込みの道 | `verify:vanos-change` |
| 3 RESULT（M6） | 改善量の差と 2u の判定、一文のまとめ | `lib/vanos/score.ts`、`VanosResult.tsx` | `verify:vanos-score` |
| シミュレーションの仕組み | シミュレーションはセッションの BIN から作り、そのセッションの実験ノートに届く（項目 `estimate`）。VANOS タブはノートから読み、ファイルは選ばない。確定したセッションなら NEXT で子を作って付ける。BIN が無ければ READ を出す。軸を変える案は見るだけで、その手順 1 の試験を計画の欄へ入れる（第 2 版。`vanos-study/1` は第 2 版に置き換えた）。TUNER の手元のブランチ `claude/vanos-session-estimate`（`feat/develop` から） | `lib/vanos/estimateV2.ts`・`notebookEstimate.ts`、`lib/notebook/rules.ts`、`scripts/notebook.mjs`（`pull` が `car.bin` を書く、`estimate`）、`VanosPanel.tsx`・`VanosStudy.tsx`、`page.tsx` | `verify:vanos-study`、`verify:notebook` |
| 声（M3） | タブの側 `tuner_vanos_*`。中継の側 `mapping_vanos_*` と topic `vanos` は `matrix-tsunagi` の手元のブランチ `claude/vanos-m3`（push・デプロイは運営者が決める） | `lib/bridge/vanosTools.ts`、`lib/vanos/excluded.ts` | `verify:vanos-bridge` |

残り：

- **車（運営者が居るとき）。** アイドルの四つの確認（設計書 §3.5）→ 部分負荷の 1 設定。最初に分かるのは、三段の止め方のどれが効くか。
- **M2 の車の分。** 純正の角度の全開を同じギア・同じ区間で 3 本以上。§9 の 2u と「半分」を決め直す。
- **M3 の残り。** 中継のブランチ `claude/vanos-m3` の push とデプロイ（運営者が決める）、声で通して確かめる、CO-WORK のノート。
- **済み（2026-12-18、運営者の OK）。** `claude/vanos-session-estimate` を `feat/develop` に入れ、`preview` に公開し、ACW 版（`e8e98d6`）をデプロイした。第 3 版を #984 のノートに送った（項目 `6e5bdeb9…`）。項目 `estimate` を知らない古い端末はノートの取り込みで止まるので、新しい種類の項目を足すときは、いつもデプロイが先。
- **新しいシミュレーションの作り方。** `OpenWAM-data/active/vanos_estimate_v<n>_<日付>/tuner.json` に `"session": "<番号>"` を書き、`vanos_estimate.py build <フォルダ> --run-missing 8`、`check`、`send`（設計書 §4.3 の「0.10」）。
- **M4。** 途中の段のシミュレーション 520 点（第 2 版）と、計算し直しのループ。
- **手順 3 の自動化。** 書いたあとの VE の走行の補正後 `kf_rf_soll` ÷「試験の前」を成績表に入れる道（いまは手順 1 の段の比だけ）。
- **画面をブラウザで確かめる。** 開発版の免責の同意を運営者が押せば、Claude が開いて確かめられる。
- MOTION（シミュレーター）の車の画面を外す（D3）。

## 7. 確かめていないこと（持ち込まない）

設計書 §13 が正本。先に知っておくこと：

- カム角の直接指令は、この車でまだ通していない。
- 記録の周期 2.35 Hz は実測（ブロック 3・19・35）。`LIVE_VANOS_SWEEP_PROTOCOL.md` の「約 3.0 Hz」より遅い。M1 の VANOS の記録の形は 2.86 Hz の見込み（計算値）。
- シミュレーションの大きさは信用できない所がある（1400〜2200 rpm、クロスパイプがあるときの排気の波）。向きと順番の手がかりとして使い、車で確かめた範囲だけ大きさを信じる。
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
OpenWAM の Motion を続けてください。
最初に CSL_Simulator/docs/MOTION_HANDOVER.md を読み、そこに書いてある順に読んでください。
D0〜D8 は決まっています。訊き直さないでください。
TUNER の VANOS の作業は手元の feat/develop にあります（手順 0〜3、シミュレータの試験まで）。
§6 の「残り」のうち、車の要らないもの（M4、手順 3 の自動化）から進め、
終わりの条件（設計書 §11.2）を通したら、短く報告してください。
```
