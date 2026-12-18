# MOTION 設計レビュー ｜ 確定したVANOSマップを、どこまで車で確かめられるか

2026年12月18日　｜　設計書 0.6　｜　OpenWAM `3b8a993`　｜　TUNER ACW `d59fb37`

**最初に伺いたいのは、全開2,400 rpmで予測した約40％の改善を、今の試験でどこまで確かめられるかです。** この点では吸気も排気も、確定案と純正の差が手順1の指令範囲を超えます。途中の角度までしか試せなかったとき、どこまでを「車で確かめた」として次の手順に渡しますか。

「先にいつもの道を走り、取れた記録から検証を組み立てる」という方針と、D0〜D8の決定を前提にしています。以下は設計者への質問です。各問の「回答で確認したいもの」は、判断に使える資料や試験の例です。

| 判断する時点 | 確認したいこと | 問い |
|---|---|---|
| M1でシミュレーションのファイルの形式を決める前 | どの角度の予測か。試験できない候補をどう扱うか | 01〜02 |
| M2〜M4でモデルを評価する前 | λの遅れ、増量、測定のばらつきを分けられるか | 03〜05 |
| M5で走行中の指令を有効にする前 | マップの再現性、実角の追従、異常時の復帰を確認できるか | 06〜08 |
| M6で書き込みを有効にする前 | 予定した変更を一緒に反映し、元の車両状態に戻せるか | 09〜10 |

## 1　シミュレーションのファイルに何を残すか

### 01　全開3,100 rpmの改善予測は、約3％と約40％のどちらですか？

[設計書 §3.5][step1] は、＋32〜43％を見込んで書き込みと補正を約3回繰り返す例を挙げています。[LightVEの調査記録][light] と12月17日の確定案を照合すると、二つの予測は異なる角度に対応します。

| 全開3,100 rpmの候補 | 吸気の表示値 | 排気の表示値 | 純正比の流入空気量変化 |
|---|---:|---:|---:|
| 純正 | 70° | 87° | 基準 |
| この回転数で改善の大きい候補 | 100° | 128° | ＋32〜43％ |
| 隣の回転数への補間も考慮した確定案 | 76° | 85° | C2 ＋2.51％、D2 ＋2.62％ |

**問い**　試験計画の本数、段階数、成績表には、それぞれどの予測を使いますか。確定案の一部だけを採用した場合、補間で変わる周辺の予測をどう更新しますか。

**回答で確認したいもの**　3,100 rpmを例に、純正・試験予定・実際の指令・書き込み候補の角度と、その角度に対応する予測を追えるシミュレーションのファイルの例。マップ表示角とDS2実角の単位・符号も区別できますか。[角度の対応表][angles]

### 02　純正±15°を超える67セルは、どの段階で検証済みになりますか？

[設計書 §11.1][safe] の指令範囲を、確定案の各ブレークポイントで純正値と比較しました。純正値のまま残る指定セルは除いています。

| VANOSマップ | 純正から値が変わるセル | 差の絶対値が15°超 | 最大差 |
|---|---:|---:|---:|
| 吸気 | 36 | 12 | 25° |
| 排気 | 75 | 55 | 45° |
| 合計 | 111 | **67** | 45° |

別に、`kf_rf_soll` の変更案130セルのうち、C2・D2の少なくとも一方で流入空気量が＋15％を超えるのは39セルです。VANOSと充填効率では軸が異なるため、二つの件数は合算できません。

**問い**　純正を基準にした±15°は、途中で書き込んだ後も同じでしょうか。全開2,400 rpmでは補間後の吸気が77°から96°、排気が93°から115°に変わり、予測はC2で＋41.14％、D2で＋38.16％です。この最終角度に届かない場合、手順2にどこまで渡せますか。

シミュレーションがない車でも一連の手順を使えるという[D8][d8]では、空気量の変化が1回10％以内と判断できる根拠をどこから得ますか。根拠が足りない場合、どの操作まで可能にしますか。

**回答で確認したいもの**　2,400 rpmの確定案と、シミュレーションがない車の2例。それぞれについて、試験可能な範囲、未検証の範囲、書き込み候補にできる範囲を分けて示せますか。

## 2　車の記録から何を判断できるか

### 03　3,500 rpmで読んだλ積分器は、何rpmの充填を反映していますか？

[設計書 §8.3][timing] の記録周期は約0.426秒です。2026年7月の4本を再集計すると、4速・相対開口85％以上で3,100〜3,900 rpmを通った区間は1本で、下記の5点が残っています。値は丸めています。

| 回転数 | 相対開口 | λ積分器 1 | λ積分器 2 |
|---:|---:|---:|---:|
| 3,347 | 94.9％ | 1.050 | 1.038 |
| 3,444 | 100.0％ | 1.033 | 1.021 |
| 3,562 | 100.0％ | 1.042 | 1.005 |
| 3,676 | 99.6％ | 1.031 | 0.990 |
| 3,783 | 99.6％ | 1.000 | 1.000 |

この5点はフィルター適用前です。設計書のブロック間のずれ約0.3秒は、4速の約280 rpm/秒で換算すると約84 rpmです。約120 rpmは記録1周期に進む量です。さらに排気の輸送やλ制御の応答にも時間がかかります。[空燃比制御の研究][sae]

**問い**　純正と変更後で加速率や排気流量が変わっても、差を取れば遅れが相殺されることを何で確かめますか。3,500 rpmでC2の108.2とD2の77.6を区別できる精度が得られなかった場合、どんな判定を返しますか。

**回答で確認したいもの**　同じ設定を繰り返したときのばらつき、取得時刻と応答遅れの扱い、独立した走行本数、両バンクの差を含む判定例。6サンプルが同じ走行に集中した場合も同じ重みでしょうか。

### 04　「表 × λフィードバック」を使える条件は、どこで判定しますか？

[設計書 §10.2〜10.3][model] は増量の影響を除く前提です。[TUNERの既存計算][calc] は温度・気圧補正、回転数ごとの負荷条件、車速、直前までの増量状態を扱います。7月のログには排気温度、λ凍結、タンクベント、油温の記録がありません。[走行領域の既存テスト][tests] は全点を `usable: true` として集計しています。

**問い**　BINで判明する設定と、各サンプルで実際に増量が効いたかをどう区別しますか。過去ログのように条件が欠けるとき、走行領域の集計、VE補正、モデル評価のうち、何に利用できますか。

**回答で確認したいもの**　同じログから「通過した点」「VE補正に使える点」「モデル評価に使える点」の件数と除外理由が分かる集計例。途中で除外した走行を戻したときも同じ結果を再現できますか。

### 05　＋6％の予測に対して車が−3％でも、モデルは合格しますか？

[設計書 §9][score] の「車の比 ÷ シミュレーションの比」をそのまま計算すると、次の3例がすべて0.9〜1.1に入ります。

| 予測 | 車からの推定 | 比の計算 | 改善量の差の絶対値 |
|---:|---:|---:|---:|
| ＋6％ | ＋4％ | 1.04 ÷ 1.06 ≈ 0.981 | 2ポイント |
| ＋6％ | 0％ | 1.00 ÷ 1.06 ≈ 0.943 | 6ポイント |
| ＋6％ | −3％ | 0.97 ÷ 1.06 ≈ 0.915 | 9ポイント |

**問い**　「向きが逆」「合った」「サンプル不足」が重なったとき、何を優先しますか。例えば1,800 rpm・相対開口20％は、計算段階でもC2が＋1.19％、D2が−2.91％です。どちらの予測を採用し、どの程度のばらつきなら方向を判断できますか。

**回答で確認したいもの**　上の3例に「ばらつきが改善量より大きい例」を加えた判定表。モデルの採用、セルの変更、＋15％制限の解除には、それぞれどんな追加条件が必要でしょうか。

## 3　試験した角度と車の状態をどう確認するか

### 06　固定角度で得た結果は、どこまで変更後のマップに当てはまりますか？

[設計書 §3.5][step1] には、マップの補間値を送る方式と、全開加速中は角度を固定する方式が併記されています。確定案の排気85％行では、3,000 rpmで125°、3,100 rpmで85°です。線形補間なら3,050 rpmは105°です。

4速の実績約277 rpm/秒を当てはめると、この100 rpmを通る時間は約0.36秒です。記録1周期より短く、その間にマップの目標値は40°変わります。これは目標値の変化で、実角の変化は未確認です。

**問い**　この区間で角度を固定して得られる結果から、実際にマップを書いた後の充填効率や実角の追従をどこまで推定できますか。吸気・排気・充填効率の各マップで回転数の軸が違うとき、どの区間をまとめて評価しますか。

**回答で確認したいもの**　同じ回転数軸に純正目標、変更後の補間目標、試験時の指令、実角を重ねた例。固定角度に対する感度が分かった区間と、マップの挙動まで確認できた区間を見分けられますか。

### 07　指令の受理、目標への到達、次の段へ進める状態をどう区別しますか？

[設計書 §11.1][safe] は実角が追いつくまで次の指令を送らない方針です。移植元の[ランプ処理][ramp] は各段の受理後に一定時間待ち、全段を送った後で到達を判定します。[到達判定][arrival] は読み取った目標と実角を比較しますが、直前に送った角度や取得時刻を引数に持ちません。

**問い**　指令前の目標と実角が一致した古いサンプルが残っているとき、新しい角度に到達したと誤認しませんか。片方のカムの値が欠けた場合や、音声の「次へ」が重複・遅延して届いた場合、何を根拠に次の段へ進めますか。

**回答で確認したいもの**　古い値、片側欠測、受理後の追従失敗、重複した「次へ」、停止後の遅延応答を模擬したとき、意図しない次の指令が出ないことを確認する試験。

### 08　「指令を止めた」後、いつ「DMEのマップに戻りました」と言えますか？

[設計書 §13][unknown] はログ継続中の解除可否と復帰時間を未確認としています。一方、[会話例][voice] では復帰を断言します。移植元の[停止処理][abort] は保持用タイマーを止めて表示を変更します。[到達待ちのタイムアウトと例外処理][timeout] には同じ停止処理が見当たりません。ブラウザが終了処理を実行できない場合もあります。[Chromeの解説][chrome]

**問い**　通常停止、記録継続中の停止、通信断、タブの凍結や強制終了で、何が指令の保持を終わらせますか。アプリからマップ相当の角度を送り続けている間と、DME自身の制御に戻った後をどう区別しますか。通信が失われた場合、どこまで確認できたと伝えますか。

**回答で確認したいもの**　各異常について、アプリが観測できること、復帰の判定根拠、画面と音声の文言、再開の可否を並べた表。アプリが動けない場合の復帰は、走行中の試験に進む前にどの環境で確認できますか。

## 4　書き込む内容と復元先をどう保証するか

### 09　VANOSと充填効率の片方だけが最終BINに残ったら、どこで止まりますか？

[D4][d4] ではVANOSをCALIBRATION、`kf_rf_soll` をALPHA-Nから反映します。[既存の適用処理][apply] は競合や範囲外の編集を個別にスキップできます。[BIN組み立て処理][build] はその戻り値を使って全件の適用を確認していません。

**問い**　片方の行を人がOFFにした場合、VANOSの一部が競合した場合、または計画後にBINが変わった場合、最終的な差分をどこで照合しますか。[手順0][step0] の「未検証セルは書かない」と[手順2][step2] の「結果がないセルはシミュレーションを使う」は、それぞれどのマップ、どの補間範囲に適用しますか。

**回答で確認したいもの**　吸気・排気・充填効率の対象セルと根拠を一組で追える例。意図的に1セルだけ欠落させたとき、機器への書き込み開始前に検出できる試験結果。

### 10　RESTOREを押すと、どの時点のどの表に戻りますか？

[設計書 §3.6][step2] は準備時のBASEに戻せるとしています。TUNERの[既存のRESTORE VE][restore] はCSL 0401の純正基準を `kf_rf_soll` に入れます。[LightVEの調査記録][light] では、対象車の補正表は480セル中357セルが純正と異なります。

**問い**　純正基準に戻す場合、試験を始める前に戻す場合、直前の正常な状態に戻す場合を、画面と保存データでどう区別しますか。途中で複数回書き込んでも、最初のBASEと各段階のBINを特定できますか。

**回答で確認したいもの**　独自補正済みのBINを使った復元試験。どの時点の吸気・排気・充填効率・パッチが戻り、どの領域は変えないのかを、読み返したバイトで確認できますか。学習値の扱いはBINの復元と分けて説明できますか。

## 5　次の担当者に、どの記述を正として渡すか

[設計書0.6][design] はM0完了・D0〜D8決定済みです。次の担当者が決定済みの事項を再び質問したり、旧案を実装したりしないよう、次の記述はどのように整理しますか。

| 該当箇所 | 引き継ぎ時に確認したいこと |
|---|---|
| [HANDOVER 冒頭][hand]・[§6][hand6]・[§9][hand9] | 冒頭に0.4、末尾にD0再質問の指示が残っています。初回の報告をM1の着手条件に更新しますか。 |
| [M0 INVENTORY §4〜5][m0] | 別アプリ、サブモジュール化、独立した `motion_` の案を、D0決定前の調査記録と明示しますか。 |
| [DESIGN §3.6][step2]・[§8.4][sync] | D4の書き込み経路、D5のSYNC移行について、未決定と読める記述を決定内容にそろえますか。 |
| [DESIGN §11.2][milestones] | 計測の妥当性、異常時の復帰、同時反映、試験前への復元を、どの段階の完了条件に入れますか。 |

## 回答の残し方

各問に対して、**現時点の回答、根拠、まだ確認できていない点、次に判断する条件**を残していただけますか。すでに実装や試験がある場合は、該当するコードや記録へのリンクだけでも確認できます。

| 問い | 現時点の回答 | 根拠となるコード・記録 | 未確認の点と判断条件 | 反映する章・段階 |
|---|---|---|---|---|
| Q番号 |  |  |  |  |

---

### 照合範囲と集計方法

- 対象は [MOTION_DESIGN.md][design]、[MOTION_M0_INVENTORY.md][inventory]、[MOTION_HANDOVER.md][hand]。リンクはレビュー時のコミットに固定しています。
- 計算結果は `OpenWAM-data/active/light_ve_map_proposal_decided_cells_20261217/proposal.json` と同じフォルダの `cells.json`。角度差は各マップの `stock` と `new` の同じ行・列を比較。充填効率の件数は `fill.cells` の各点でC2・D2の `inlet_gain_pct` の大きい方が15を超える点を集計しました。予測値は実車で確認した改善量ではありません。
- 走行記録は `OpenWAM-data/active/app_data/telemetry/` の2026年7月17〜18日の4本、計4,497サンプル。ギアは[既存の判定条件][gear]に沿った推定です。車両識別情報と生ログは添付していません。
- 今回の確認は文書・コード・保存済みデータの照合までです。実車への指令、書き込み、異常時の復帰試験は行っていません。

[design]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md
[step0]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L155-L172
[step1]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L174-L206
[step2]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L208-L217
[safe]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L770-L786
[d8]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L891-L904
[d4]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L858-L863
[score]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L699-L714
[timing]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L671-L686
[model]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L724-L737
[unknown]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L921-L929
[voice]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L354-L359
[sync]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L688-L695
[milestones]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_DESIGN.md#L788-L802
[hand]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_HANDOVER.md
[hand6]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_HANDOVER.md#L74-L90
[hand9]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_HANDOVER.md#L114-L124
[inventory]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_M0_INVENTORY.md
[m0]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/MOTION_M0_INVENTORY.md#L64-L84
[light]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/Source/LightVE/README.md#L42-L45
[angles]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/docs/LIVE_VANOS_SWEEP_PROTOCOL.md#L59-L66
[ramp]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/hooks/useVanosSweep.ts#L156-L196
[abort]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/hooks/useVanosSweep.ts#L107-L124
[timeout]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/hooks/useVanosSweep.ts#L198-L206
[arrival]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/lib/sweep/controller.ts#L48-L62
[tests]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/lib/motion/drivenRegion.test.ts#L101-L119
[gear]: https://github.com/mushitaro/OpenWAM/blob/3b8a9934a424e058bf86a9d32c20776f528a7236/CSL_Simulator/frontend/lib/motion/drivenRegion.ts#L59-L66
[calc]: https://github.com/mushitaro/mss54hp-csl-convert-tuner/blob/d59fb3727dfb9b6d82947be9e10c038e835f451a/src/lib/ve-calculator/calculator.ts#L1701-L1794
[apply]: https://github.com/mushitaro/mss54hp-csl-convert-tuner/blob/d59fb3727dfb9b6d82947be9e10c038e835f451a/src/lib/calibration/apply.ts#L29-L65
[build]: https://github.com/mushitaro/mss54hp-csl-convert-tuner/blob/d59fb3727dfb9b6d82947be9e10c038e835f451a/src/lib/binary-engine/buildImage.ts#L292-L299
[restore]: https://github.com/mushitaro/mss54hp-csl-convert-tuner/blob/d59fb3727dfb9b6d82947be9e10c038e835f451a/src/lib/binary-engine/patcher.ts#L331-L352
[sae]: https://doi.org/10.4271/981065
[chrome]: https://developer.chrome.com/docs/web-platform/page-lifecycle-api
