DOCER (Tan, Wagner & Treude 2024) on the 200 study repositories, as published.

DOCER: https://github.com/wesleytanws/DOCER, tag v1.0.0
(commit c95eaf143e17bc4f46e80b54a327c127a3977499), extended analysis (every
first-parent commit), code unchanged. Each job runs a fresh copy of the tagged
files on one repository, checked out at its frozen commit from the copy already
on the cluster. Wikis are not included (the study covers the README only).
The report script needs pandas 1.5.3 (it fails with pandas 2); it runs in its own
Python environment. GNU Parallel is the version installed on the cluster.

Folders on the cluster (all under $SCRATCH):
    docer/                        DOCER, cloned from GitHub at tag v1.0.0
    readme_study/repositories/    the study repositories (bare copies)
    docer_study/                  this package

Scripts, run in docer_study/:
    bash scripts/d1_check.sh                 check DOCER, Python and the repositories
    bash scripts/d2_submit.sh ACCOUNT [hours] [memory]
                                             one job per repository without a result
    bash scripts/d3_status.sh                progress; packs the results at the end

study_list.tsv: repository, copy folder, frozen commit (tab-separated).
Results: results/<copy folder>/ with DOCER's report (<owner>_<name>_all.csv), its
four output tables (all_*.csv) and run_record.txt; DONE marks a finished job.
