# OpenWAMの共通データ保管先

このPCの物理保管先は `C:/Users/kazuh/OpenWAM-data`。各エージェント・worktreeは同じ `STORAGE_POLICY.md` と `catalog.json` を参照する。

元のbuild、calib_data、アプリdata、旧整理作業のパスは、SHA確認後に同一ボリュームで移動し、互換ジャンクションで参照を維持する。移動対象と全件照合結果は `operations/storage_20261117/consolidation_complete.json` と各move台帳で確認する。コードとGit履歴を移動・削除する作業ではない。

従来/修正モデルの通常出力、最適化、校正、dyno、キャッシュは `app.project_storage` を使う。新規計算は空き5GiB以上、従来モデル実行中は2GiB以上を要求する。任意キャッシュの追加保存は1GiBまでとし、証拠を自動削除しない。環境変数によるキャッシュ指定もプロジェクト保管先外を拒否する。

記録・復元方法は共通保管先のREADME、今回の実削減量と限界は `operations/storage_20261117/REPORT.md`、削除したファイルとZIP内位置は `removed.jsonl` / `priority_removed.jsonl` にある。検証用2枝、現在のVE入力・結果、未達の科学判定は保持する。20セル精度確認の完了を意味しない。

数値計算を起動しない保存先テストを実施。複数checkoutの登録先一致、パス逸脱/別プロジェクト拒否、空き容量・キャッシュ上限、保存先変更前後の生成入力全バイト一致を確認する。
