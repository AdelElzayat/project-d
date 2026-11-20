# Week 5 - Evaluation Clip Annotation

## 1. Scope

The first held-out evaluation clips are the two clips already selected in
`docs/week4_clip_manifest.csv`:

| Clip | Source | Role |
|---|---|---|
| `video 2.mp4` | Shared Drive / Tracking Data / Videos | evaluation |
| `video 3.mp4` | Shared Drive / Tracking Data / Videos | evaluation |

`video 1.mp4` is excluded because it was used for tuning in Week 3.
`video-sample.mp4` is excluded because it is the Week 4 tuning clip. Neither
tuning clip may be used to report evaluation numbers.

The class definitions, visibility threshold, track-ID rules, drawing rules and
export requirements are defined in `docs/week3_annotation_guide.md`. This
document records the execution plan, the agreed class mapping and the status of
the first evaluation clips. It does not replace the annotation guide.

## 2. Clip metadata

The source videos are not stored in Git. The manifest currently has no recorded
frame rate, resolution or length for either evaluation clip.

| Clip | Source | FPS | Width | Height | Frames |
|---|---|---:|---:|---:|---:|
| `video 2.mp4` | Shared Drive / Tracking Data / Videos | pending | pending | pending | pending |
| `video 3.mp4` | Shared Drive / Tracking Data / Videos | pending | pending | pending | pending |

Record the values from the original files before creating the CVAT tasks. A
wrong frame rate changes every speed and dwell result derived from the clip.

## 3. Annotation status

| Clip | Annotation set | MOT export | YOLO export | CVAT task | Annotator | Reviewer | Status |
|---|---|---|---|---|---|---|---|
| `video 2.mp4` | unassigned | not exported | not exported | not recorded | unassigned | unassigned | `planned_not_annotated` |
| `video 3.mp4` | unassigned | not exported | not exported | not recorded | unassigned | unassigned | `planned_not_annotated` |

The status matches `docs/week4_clip_manifest.csv`. No ground-truth rows have
been added for these clips.

Manual first-pass ground-truth counts are recorded in
`docs/week5_evaluation_ground_truth_counts.csv`. Both counts are `pending` for
each evaluation clip because the source videos and CVAT access are not
available in this checkout. Counts must not be inferred from detector or
tracker output.

The source videos are in the shared drive, which is not available in this
checkout, and the manifest has no CVAT instance URL or account. Annotation must
be performed by a human annotator in CVAT with model predictions hidden. Copying
the tuning clip's annotation or generating boxes from the detector would
violate the evaluation rules in `docs/week3_annotation_guide.md` and would make
the evaluation numbers meaningless.

## 4. CVAT setup

Use one CVAT project and one task per clip.

| Setting | Value |
|---|---|
| Project | `traffic-eval` |
| Labels | `person`, `car` |
| Ignore attribute | boolean `ignore` on both labels |
| Task type | video |
| Frame step | 1 |
| Segment size | 1 |
| Overlap | 0 |
| Chunk size | default |
| Image quality | original |
| Pre-labeling / auto-annotation | disabled |

Annotation rules:

- Annotate in track mode, not as independent boxes per frame.
- Do not upload or display model predictions while annotating.
- Use the class and visibility rules in `docs/week3_annotation_guide.md`.
- Place the bottom edge on the ground contact point: feet for a person, tyre
  contact for a car.
- Put a keyframe at least every 10 frames and at every track start, end, and
  direction change.
- Keep one integer track ID per object for the whole clip. Do not reuse an ID
  for a different object.

### Class mapping

CVAT numbers labels by their order in the project. The project label order is
`person`, then `car`, so the exports use the following IDs:

| Export | `person` | `car` |
|---|---:|---:|
| CVAT MOT 1.1 | 1 | 2 |
| CVAT YOLO 1.1 | 0 | 1 |
| Model class ID | 0 | 2 |

The MOT mapping matches the existing Week 4 convention:
`--class-map 1:0,2:2`.

The YOLO mapping needs `0 -> 0` and `1 -> 2`. Check one exported file by hand
before annotating the full set, as required by `docs/week3_annotation_guide.md`.

## 5. Export and storage

Store annotation exports next to the existing tuning clip:

```text
cv_worker/annotations/video 2/gt/gt.txt
cv_worker/annotations/video 2/gt/labels.txt
cv_worker/annotations/video 2/yolo/
cv_worker/annotations/video 3/gt/gt.txt
cv_worker/annotations/video 3/gt/labels.txt
cv_worker/annotations/video 3/yolo/
```

The directory name must match the video stem because
`cv_worker/tracking_metrics.py` looks for
`<annotations>/<video_stem>/gt/gt.txt`. For `video 2.mp4`, the stem is
`video 2`.

Export both formats for every clip:

- **MOT 1.1:** frame, track ID, box, class. Used for tracking and counting
  evaluation.
- **YOLO 1.1:** per-frame class and normalized box. Used for detection
  evaluation. YOLO has no track IDs.

Do not commit raw videos. Commit only the annotation exports and the updated
manifest.

## 6. Quality control

Before marking a clip as annotated:

- [ ] The clip metadata is recorded in the manifest.
- [ ] MOT and YOLO exports exist for the clip.
- [ ] One exported file was checked by hand for the class mapping.
- [ ] No track changes class.
- [ ] No track ID is reused for a different object.
- [ ] Bottom edges sit on feet or tyres, not on shadows.
- [ ] The number of unique track IDs matches the annotator's first-pass count.
- [ ] A different person reviewed every 30th frame, plus every track start,
      end and ID change.
- [ ] The manifest records the annotation version, CVAT task URL, annotator and
      reviewer.

The pilot check from `docs/week3_annotation_guide.md` still applies: two people
annotate the same short clip independently and at least 90% of boxes must match
at IoU >= 0.7 before the rest of the set is annotated.

## 7. Handoff steps

Once the source clips and CVAT access are available:

1. Read the original clip metadata and update the manifest.
2. Create the `traffic-eval` project and one task per clip.
3. Annotate the clip using `docs/week3_annotation_guide.md`.
4. Export MOT 1.1 and YOLO 1.1 with the agreed names.
5. Run the quality-control checklist above.
6. Update `docs/week4_clip_manifest.csv` with the annotation version, CVAT URL,
   account, and `annotated` status.
7. Commit the exports and manifest, not the raw videos.

## 8. Current blocker

| Missing item | Where it is needed | Why it blocks |
|---|---|---|
| `video 2.mp4`, `video 3.mp4` | Shared Drive / Tracking Data / Videos | CVAT tasks cannot be created and boxes cannot be drawn without the source video. |
| CVAT instance URL and account | `cvat_url`, `cvat_account` columns in `docs/week4_clip_manifest.csv` | The annotation cannot be uploaded, reviewed or exported without the project. |
| Annotator and reviewer assignment | Manifest and this document | The guide requires one annotator and a different reviewer per clip. |

The CV/QA owner with shared-drive and CVAT access should provide these items,
then execute Section 7.

## 9. Change log

| Date | Change |
|---|---|
| 2026-11-20 | Recorded the first evaluation clip plan, CVAT setup, class mapping, export layout and current blocker. |
| 2026-11-20 | Added the manual ground-truth count record for both evaluation clips; counts remain pending until the source videos and CVAT access are available. |
