# Motion M0 — 棚卸し（設計書とコードの突き合わせ）

| | |
|---|---|
| 書いた日 | 2026-12-18 |
| 書いた | Claude Code（Opus。引き継ぎ `MOTION_HANDOVER.md` §6.1） |
| 読んだコード | TUNER `mushitaro/mss54hp-csl-convert-tuner` の `preview`（ACW 版、`d59fb37`）と `main`（`ab1135c`）／MONITORING `mushitaro/E46M3-Monitoring` の `main`（浅い clone、2026-12-18）／Matrix の中継 `mushitaro/matrix-tsunagi-dev` の `bridge/`（`2e3b768`）／この repo の `CSL_Simulator/frontend` |
| 読んでいない | 土台 `tsunagi-m-platform`（委任の scope の作り方）。運営者の PC にだけある `OpenWAM-data` |
| 状態 | コードは変えていない。食い違いは設計書 0.5 に入れた（§14） |

**D0 が決まる前の調査の記録。** §1 の F1〜F6 と §2〜§3 のコードの事実は今も使える。§4〜§5 の「別のアプリ」「サブモジュールで束ねる」「`motion_` の頭」の案は採らなかった（2026-12-18、D0 は TUNER ACW の中の作業、D2 は不要、D3 で名前は VANOS）。いまの形は設計書 §4（0.6 以降）。

設計書 §4.2・§4.4・§5・§6 を、コードで確かめた事実に置き換えるための一覧。**コードが事実**で、設計書はこれに合わせて直した。

---

## 1. 結論（設計を動かす 6 つ）

| # | 設計書が置いていた前提 | コードで分かったこと | 効く所 |
|---|---|---|---|
| F1 | TUNER をまるごと土台として束ね、上に Motion のタブを足す（§4.1、D0 の A） | TUNER の画面は `src/app/page.tsx` 一枚（7,809 行）に組まれている。束ねて使えるのは `lib/`（`buildImage`、`patcher`、`ve-calculator`、`log-engine`、`dme-link`）と hook（`useDmeLink`、`useBinaryFile`、`useSessionDb`）まで。ハブのリング、マニフェストの組み立て、WRITE の可否の判定（`writeChangesCar`）、書いたあとの流れは page.tsx の中にあり、束ねられない。Matrix も TUNER の `lib/` だけを束ね、順番を写して、golden の hash で一致を確かめている（`src/mapping/tuner.ts`） | D0 の A は「画面の組み立てを二つ目に作る」形になる |
| F2 | VANOS マップを書くには、マニフェストに「VANOS 吸気」「VANOS 排気」の行を足す（§3.6） | TUNER ACW には CALIBRATION タブがあり、`KF_EVAN1_SOLL`（slave `0x18D0`、16×16）と `KF_AVAN1_SOLL`（slave `0x1BF6`、16×16）がもう目録に在る。セルの変更は `CalEdit` として一つの `buildImage` を通って書かれ、AI は `mapping_calibration_edit` で置ける（読み返して「はい」のあと。書くのは人） | 手順 2 の VANOS は、新しい行を作らずに今の道で書ける |
| F3 | `kf_rf_soll` に書けるのは `composeVeGrid` の一か所だけ（D4） | VE の導出（ALPHA-N の行）は `writtenVeGrid` の一か所。ただし CALIBRATION の編集も `kf_rf_soll` のバイトに書ける。ALPHA-N が ON の間だけ、その編集は衝突として止められる（`armedWriterSpans`、`editConflicts`） | D4 の問いは「持ち主を足すか」ではなく「CALIBRATION の編集で置くか、ALPHA-N の導出に Motion の種を足すか」 |
| F4 | カムの目標角の上書きを、MONITORING の「車に送ってよいものの表」の行として足す（§4.2） | 表は `@tsunagi/monitoring-engine` の `OWNER_DECISION`。エンジンの部品を動かすもの（`a_engine`）は `when: 'parked'` で、送る直前に車速 0・電圧 12 V 以上を測る（`measureBeforeSend`）。走行中に送る行は一つも無い | 手順 1（走りながら角度を変える）は、今の表のままでは通らない。D1 は、M のツール共通の決まりに例外を作るかどうかの判断 |
| F5 | Matrix の中継は、タブが道具を申告し、接頭辞でタブに渡す（§4.4） | 半分正しい。MONITORING と MAINTENANCE はタブの hello で道具を申告する（`ledger: 'hello'`）。TUNER（`mapping_`）の 29 の道具は中継のコードに書かれている（`ledger: 'code'`、`bridge/src/mcp.ts`）。部屋は「カテゴリ × Mainstay × 人」に一つで、一つのタブだけが答える（`room.ts`） | `mapping_` を Motion と TUNER で分け合うと、一つの部屋を二つのアプリが取り合う。新しい頭（`motion_`）なら `apps.ts` に行を一つ足し、`ledger: 'hello'` で申告させる |
| F6 | 学習値のリセットは「書き込みのたびに」、VANOS の学習は読むだけ（§3.3） | TUNER のリセット（`TUNE_ADAPTATION_CLEAR`、mask1 `0x07`）は 2026-08-15 から VANOS を消さない（消すと実際のカム角が動き、測る量が乱れるため）。VANOS だけを消す `VANOS_ADAPTATION_CLEAR`（`0x40`）が別にあり、TUNER の文書は「カム角の指令の前には VANOS の学習を消す」と書く | 書き込みのあとは TUNER のリセット。カムのテストの前に一度だけ VANOS の学習を消す（停車中、読み返して「いいよ」） |

---

## 2. TUNER（ACW 版 `preview`）— 設計書 §5 の一覧の照合

| 設計書 §5 の機能 | コードの在りか（`preview`） | 照合 |
|---|---|---|
| 免責 | `components/DisclaimerDialog.tsx`、`hooks/useDisclaimer.ts` | ある |
| 接続・つなぎ直し・切断 | `hooks/useDmeLink.ts`、`lib/dme-link/webSerialDmeLink.ts`（`connect`・`reconnect`・`disconnect`） | ある |
| DME の同一性 | `components/DmeIdentityDialog.tsx`、`lib/dme-link/identity.ts` | ある |
| BIN の読み取り・セッション | `hooks/useBinaryFile.ts`、`hooks/useSessionDb.ts`、`components/SessionList.tsx`、`lib/db/` | ある |
| パッチ | `lib/binary-engine/patcher.ts`（`readLogicPatches`・`patchOnImage`・`readPatchStatus`）、`buildImage.ts` の `BuildToggles` | **直す**：今の行は PATCH（MAP と LTFT MIN は表示だけ）、WOT TH、K HOLD（`kl_rf_korr_rf_min` の下限を保つ）、TANK VENT（表示だけ。PATCH に付いて書かれる）。**RF GATE は廃止**され、古い BIN に残る値を読むだけ（`patcher.ts` 551 行） |
| 学習値の読み取りとリセット | `components/AdaptationResetDialog.tsx`、`lib/dme-link/adaptationBlocks.ts`、`useDmeLink.ts` の `clearTuneAdaptations` | ある。VANOS は消さない（F6）。`clearVanosAdaptations` が別にある |
| WRITE / RESTORE マニフェスト | `components/WriteManifest.tsx`、`lib/writeManifest.ts`。行の組み立ては `page.tsx`（5012〜5227 行） | 部品はある。組み立ては page.tsx（F1） |
| 書く BIN の組み立て | `lib/binary-engine/buildImage.ts`（純粋関数。下ろす・保存・WRITE・門の全部がこれを呼ぶ） | ある。束ねられる |
| フラッシュ | `useDmeLink.ts` 1166 行 → `webSerialDmeLink.writePartialBin` | ある。hook ごと束ねられる |
| チェックサム | `lib/checksum/` | ある |
| フラッシュの回数 | `components/FlashCounterResetDialog.tsx`、`lib/dme-link/flashCounter.ts` | ある |
| VE の記録と補正 | `lib/log-engine/`、`lib/ve-calculator/`（`calculator.ts`、`composeVeGrid.ts`、`cellCoverage.ts`） | ある |
| RF KORR | `lib/ve-calculator/rfKorrTuner.ts`・`rfKorrRoutes.ts`・`egtTables.ts`、`components/RfKorrTable.tsx` | ある |
| ログの絞り込み・除いた理由 | `components/FilterConfigPanel.tsx`、`components/DropCensus.tsx`、`lib/log-engine/dropReasons.ts` | ある |
| BIN のダウンロード | `lib/download.ts` | ある |
| 練習用のリンク | `lib/dme-link/mockDmeLink.ts`、`mockDrive.ts` | ある |
| 機能ステージ | `lib/features.ts`（`stable` / `experimental` / `preview-only`） | ある。ACW だけに出すタブの仕組みがもう在る |
| **設計書に無かったもの** | CALIBRATION タブ（目録 2,529 項目、VANOS マップを含む）、CO-WORK（`useNotebook`、`CoworkPanel`）、OBSERVE、SYNC（`useSessionSync`）、Matrix のタブ側（`lib/bridge/`、`useAssistantBridge`） | 手順 2・CO-WORK のノート・SYNC はこれを使う |
| **TUNER に無いもの** | カム角の直接指令（DS2 `0x0C`）。TUNER のどのコードにも無い。在るのは `CSL_Simulator/frontend/lib/dme-link`（`setVanosTarget`、`buildVanosTargetPayload`）だけ | Motion の持ち物（§4.2 のとおり） |

`CSL_Simulator/frontend/scripts/check-ported.mjs` を TUNER の `main` と `preview` の両方に当てた：4 ファイルと 11 ブロックがどちらとも一致（2026-12-18）。

## 3. MONITORING — 束ねるもの

| 仕組み | 在りか | Motion での扱い |
|---|---|---|
| 車に送ってよいものの表 | `packages/monitoring-engine/src/policy.ts` の `OWNER_DECISION`（性質 20 種）と `OWNER_RULES` | 束ねられる（ワークスペースのパッケージ、ビルド無しの TS）。ただし走行中に送る性質は無い（F4） |
| 止まる理由・送る前の測定・一度に一つ | `stopReasons.ts`、`runGate.ts`、`actuationGate.ts` | 止める条件の閉じた一覧の形は使える。カム角の止める条件（λ 積分器 1.15 ほか）は Motion が足す |
| 能力の答え | `packages/monitoring-engine/src/capabilities.ts`、`src/lib/bridge/capabilities.ts` | 同じ形で `motion_capabilities` を作る |
| タブの道具の申告 | `src/lib/bridge/tools.ts`、`bridgeClient.ts`（hello `proto: 2`） | 同じ形で申告する（F5） |
| VANOS の作動テスト | SGBD の目録に `STEUERN_EVANOS*`・`STEUERN_AVANOS*` がある（`ecuCatalog.ts`） | 停車中の作動テスト。手順 1 の指令とは別物 |

## 4. Matrix の中継 — Motion を足すときに変わる所

| 所 | 今 | Motion を `motion_` で足すなら |
|---|---|---|
| `bridge/src/apps.ts` の `AppId` と `APPS` | `mapping`・`monitoring`・`maintenance` | 行を一つ足す。`ledger: 'hello'`、`guideTool: 'motion_guide'`、`capabilitiesTool: 'motion_capabilities'` |
| 部屋 | `<カテゴリ>@<mainstay>:<人>`、一つのタブだけが答える | Motion の部屋が別にでき、TUNER のタブと取り合わない |
| 入口 | `/mcp/works` が全カテゴリを一つに並べる | 増えない |
| 名前の検査 | `verify/names.test.mjs`（名前はカテゴリから作る） | `motion` がカテゴリでないと、この検査の前提（id ＝ カテゴリ）から外れる → D2 |
| 委任の scope | 土台が `<id>.read|control` を出す | 土台の側にも `motion` が要るはず（土台のコードは読んでいない） |

`mapping_` を Motion と分け合う（D2 の C）と、`mapping` の部屋に TUNER のタブと Motion のタブが並び、ナビで開いた方がもう一方から AI を取る（`room.ts`、4002・4003）。分け合う仕組みは中継に無い。

## 5. 束ねるもの・コピーのまま残すもの・Motion が持つもの

| 区分 | もの | 縛り方 |
|---|---|---|
| 束ねる（サブモジュール、固定したコミット） | TUNER の `lib/`（`binary-engine`、`checksum`、`dme-link`、`ve-calculator`、`log-engine`、`calibration`、`db`）と hook | Matrix と同じ。固定したコミットの記録と、組み立ての順を golden の hash で縛る検査 |
| 束ねる | MONITORING の `@tsunagi/monitoring-engine`（表・止まる理由・能力の答え） | 同上 |
| コピーのまま残す（今あるもの） | `CSL_Simulator/frontend` の `lib/checksum`・`dme-link` の 4 ファイルと 11 ブロック | `check-ported.mjs`。束ねる形に移ったら消す |
| Motion が持つ | カム角の指令・ランプ・到達の判定（`lib/sweep`、`ds2.ts` の `setVanosTarget`）、シミュレーションのファイル、走行データの範囲と走り方の傾向、比較表 | Motion の試験 |
| TUNER の側を変える（どの D0 でも） | 手順 2 で `kf_rf_soll` にシミュレーションの比を入れる道（F3）。VANOS を書いたら学習値の扱いを確かめる行 | TUNER の PR。運営者の承認 |

## 6. まだ確かめていないこと

- 土台が新しいカテゴリの委任をどう出すか（`tsunagi-m-platform` を読んでいない）。
- CALIBRATION の編集で `KF_EVAN1_SOLL` のブレークポイント（軸）も書けるか。目録は値（z）だけを編集の対象にしている読み。
- `mapping_calibration_edit` を、走行の結果から何十セルも置く使い方に耐えるか（今は 1 セルずつ読み返す形）。
