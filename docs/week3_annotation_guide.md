# Evaluation Clip Annotation Guide


## 1. Purpose

We measure the system against human-made "ground truth". Annotations from this guide are used to compute:

- **Detection:** precision, recall, mAP@0.5 for `person` and `car`.
- **Tracking:** ID switches, fragmentation, and how well tracks follow objects.
- **Analytics:** unique counts per class and movement direction.

Two rules protect the results:

1. Evaluation clips are never used for training or tuning. Clips used for tracker tuning (for example `calibration_video_1`) must not be reused for evaluation.
2. Annotators must not look at model predictions while annotating. Pre-labeling with the model is not allowed on evaluation clips, because it biases the ground truth toward the model's mistakes.

## 2. Classes

| Label | Model `class_id` | Annotate |
|---|---|---|
| `person` | 0 | Pedestrians. Cyclists and motorcyclists: box the **rider only**, not the vehicle. |
| `car` | 2 | Cars, taxis, SUVs, pickups, minivans. Parked cars **are** annotated. |

Not annotated: trucks, buses, motorcycles, bicycles, and anything else. The evaluation script drops detections of other classes before scoring. Also not annotated: people or cars in posters, screens, reflections and statues, and people sitting inside a car (the car is annotated).

> **Class-ID mapping warning.** The YOLO export numbers classes by the order of the labels in the CVAT project. If the project has only `person` and `car`, the export gives them 0 and 1, but the model uses 0 and 2. Either create the labels so the exported IDs are 0 and 2, or remap in the evaluation script. Whichever is chosen, check one exported file by hand before annotating the full set.

## 3. What counts as visible

- Annotate an object when **at least 30% of its full area is visible**. Estimate the full area as the object would look unobstructed.
- Below 30% (an arm, a bumper edge), do not annotate.
- An object cut off by the frame edge follows the same 30% rule. Clip the box to the frame edge.
- **Occlusion:** box only the visible pixels, not the guessed full extent.
- **Ignore regions:** if a crowd is too dense to separate individuals, or objects are too small to judge, draw a box with the attribute `ignore = true`. Detections inside ignore regions are not scored.

## 4. Drawing boxes

- Fit the box tightly to the outer visible pixels, with no margin.
- **The bottom edge matters most.** The analytics engine derives position and movement direction from the bottom of the box. For a person, place it at the feet. For a car, place it where the tires touch the ground.
- Exclude shadows and reflections.
- Include things the person holds or wears close to the body (bag, umbrella). Exclude long items that stick out (poles, ladders).
- Overlapping objects get separate boxes. Boxes may overlap.

## 5. Track IDs

- Annotate in CVAT **track mode**, not as independent boxes per frame.
- Each object gets an **integer ID**, unique within the clip, starting at 1 and never reused.
- **Hidden but still in the scene** (behind a pole, a car, another person): keep the **same ID** when it reappears.
- **Left the frame and re-entered:** assign a **new ID**.
- A track starts on the first frame where the 30% rule is met.
- **Never change the class of a track.** If you find a mislabel, fix the whole track. The analytics engine rejects a track whose class changes.
- Place a keyframe at least every 10 frames, and at every change of direction, start of occlusion and end of occlusion. Interpolation between keyframes drifts on curved or irregular motion, so scrub through each track before finishing.
- When objects cross paths, step through frame by frame and confirm the IDs did not swap.

## 6. Clip-level ground truth

The expected unique count per class for a clip is the number of distinct track IDs of that class in the final annotation. As a check, the annotator also counts objects by eye on a first pass, and the two numbers must match. A mismatch means a missed object or a wrongly split track.

## 7. Tooling and export

- **Tool:** CVAT (cvat.ai or a self-hosted instance).
- **Export both formats for every clip:**
  - **MOT 1.1:** frame, ID, box. Used for tracking and counting evaluation.
  - **YOLO 1.1:** per-frame class and normalized box. Used for detection evaluation. YOLO files do **not** contain track IDs, so they cannot be used alone for tracking.
- **Frame numbers:** CVAT's MOT export is 1-based. State in the evaluation script whether the pipeline's frame index is 0-based or 1-based, and convert in one place.
- **Naming:** `<clip_id>_v<N>` for annotation sets, for example `street_day_01_v2`. Increase the version on every correction and note what changed in the change log below.
- Do not commit raw videos to git. Store them in an agreed shared location and record the clip's source, frame rate, resolution and length in the clip list.

## 8. Quality control

- Every clip is annotated by one person and **reviewed by a different person**.
- The reviewer checks every 30th frame, plus every track start, end and ID change.
- Pilot check: two people annotate the same short clip independently. Boxes count as matching at IoU >= 0.7. If less than 90% match, revise this guide before annotating the rest.
- Before submitting a clip, confirm:
  - [ ] No class changes inside any track
  - [ ] No ID reused for a different object
  - [ ] Bottom edges sit on the feet or tires, not on shadows
  - [ ] Both MOT and YOLO exports exist and the class IDs were checked
  - [ ] Unique counts match the first-pass count

## 9. Edge cases

| Situation | Rule |
|---|---|
| Person partly behind a car, more than 30% visible | Box the visible part. Keep the ID. |
| Object leaves view for a few frames, still inside the frame area (hidden) | Same ID on return. |
| Object exits the frame edge and returns later | New ID. |
| Group of people too dense to separate | Ignore region. |
| Very dark or blurred object you cannot identify | Ignore region, or skip if clearly unidentifiable. |
| Cyclist | One `person` box on the rider. |
| Parked car | Annotate as `car`. |
| Car image on a billboard or screen | Do not annotate. |

## 10. Open decisions for the team

These are proposed defaults and need agreement before annotation starts:

- [ ] Whether trucks, buses and vans are in or out of scope.
- [ ] The 30% visibility threshold and the ignore-region rule for small objects.
- [ ] The class-ID mapping approach (see the warning in section 2).
- [ ] The storage location for videos and annotation exports.
- [ ] Who annotates and who reviews each clip.

