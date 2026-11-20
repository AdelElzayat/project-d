# Week 5 - Speed Calibration Method

## 1. Objective

Estimate the ground-plane speed of tracked people and cars from a fixed camera.
The method converts the image-plane reference point of a bounding box into
metres on the ground plane and divides the ground distance by the elapsed video
time.

The design is independent of the detector and tracker. It consumes the same
track IDs and boxes that the evaluation already uses.

## 2. Reference point convention

The reference point is the bottom-centre of the bounding box:

```text
u = (x1 + x2) / 2
v = y2
```

This is the existing default of
`cvcore/tracking/trajectory.py:bbox_reference_point()`. It is used for line
crossing, zone transitions and movement direction, so speed must use the same
point.

For a person, the point must sit at the feet. For a car, it must sit where the
tyres touch the ground. It must not sit on a shadow, reflection or the top of a
vehicle.

The reference point is only valid when it lies on the calibrated ground plane.
An object on a raised surface, a ramp or a kerb is outside the calibrated
region.

## 3. Ground plane and reference points

The ground plane is the flat surface on which the objects move. For the parking
lot clips this is the asphalt surface, including the painted parking bays.

A calibration survey records image points and their measured positions on that
plane. At least four non-collinear points are required. Six to eight points are
recommended, with at least two points held out for validation.

### 3.1 Point selection

| Requirement | Detail |
|---|---|
| On the ground | The point must be a physical point on the driving surface, not on top of an object. |
| Stable | Use painted line intersections, parking-bay corners, manhole centres, drain corners or the base of a fixed kerb. |
| Spread | Cover the area where objects move, including near and far parts of the frame. |
| Non-collinear | At least three points must not lie on one line. Four points on two parallel parking lines are not enough on their own. |
| Same plane | Do not mix the road surface with a raised pavement, ramp or kerb top. |
| Visible | The point must be visible and unambiguous in the original resolution. |
| Measured | Measure the real-world position with a tape or laser; do not assume a standard parking-bay size. |

Avoid shadows, moving objects, reflections, sign posts, car roofs, window
frames and points outside the frame.

### 3.2 Local world coordinate system

Choose an origin on the ground plane and two perpendicular axes. A practical
choice is one parking-bay corner as the origin, the long axis of the bay as
`+Y`, and the perpendicular direction as `+X`. Record every reference point in
metres relative to that origin.

Keep the survey sheet with the clip metadata: clip name, camera, image size,
date, surveyor, point descriptions, pixel coordinates and world coordinates.

## 4. Homography from image to ground

A planar homography maps an image point `(u, v)` to a ground point `(X, Y)` in
metres:

```text
[X']   [h11 h12 h13] [u]
[Y'] = [h21 h22 h23] [v]
[W']   [h31 h32 h33] [1]

X = X' / W'
Y = Y' / W'
```

The matrix is defined up to scale, so fix `h33 = 1` during estimation.

For each correspondence between image point `(u, v)` and world point `(X, Y)`,
the direct linear transform gives two equations:

```text
[u, v, 1, 0, 0, 0, -X*u, -X*v, -X] h = 0
[0, 0, 0, u, v, 1, -Y*u, -Y*v, -Y] h = 0
```

Stack the equations for all fit points and solve for the nine-vector `h` with
singular value decomposition. The singular vector for the smallest singular
value is the solution.

Normalise the image and world coordinates before solving (Hartley
normalisation) to keep the system well conditioned, then undo the normalisation
to obtain the final matrix.

Use the fit points to estimate the matrix and keep the holdout points for
validation. If a holdout point has a large residual, check whether it was
misclicked or lies off the ground plane before including it.

### 4.1 Scale-only fallback

If only one known distance is available and the objects move parallel to the
image plane at a constant depth, a scale factor can be used:

```text
metres_per_pixel = known_distance_m / pixel_distance
speed_mps = pixel_displacement * metres_per_pixel / elapsed_seconds
```

This is only valid in a narrow band at the calibrated depth. It is not a
substitute for a homography when the object moves towards or away from the
camera. Use it only as a temporary check.

## 5. Speed calculation

For frame `t` with reference point `(u_t, v_t)`:

```text
P_t = H * [u_t, v_t, 1]^T
P_t = (X_t / W_t, Y_t / W_t)
```

The instantaneous ground speed is:

```text
v_t = ||P_t - P_{t-1}|| / ((f_t - f_{t-1}) / fps)
```

where `f_t` is the video frame number and `fps` is the source frame rate. Use
the frame index and the container frame rate. Do not use processing time or
wall-clock time.

Convert to kilometres per hour with:

```text
speed_kph = speed_mps * 3.6
```

### 5.1 Windowing and outliers

A single-frame difference is noisy because the box bottom moves by a few
pixels. Report a windowed speed instead:

- Collect instantaneous speeds over a window of 5 to 7 consecutive observations.
- Use the median of the window, or fit a straight line to ground distance
  against time and use its slope.
- Require at least 5 observations before reporting a speed.
- Reset the window after a track gap, an ID change or a frame jump.
- Reject a sample when the point is outside the calibrated region or the box
  bottom is not on the ground plane.
- Do not report speed for a track whose displacement is below the stationary
  threshold.

The stationary threshold is a design parameter. A value around 0.5 km/h is a
reasonable starting point for a fixed camera and can be adjusted after the
first validation run.

### 5.2 Output

A speed result should carry:

| Field | Meaning |
|---|---|
| `track_id` | Track identity used by the evaluation. |
| `camera_id` | Camera that owns the calibration. |
| `frame` | Last frame in the speed window. |
| `speed_mps` | Windowed ground speed in metres per second. |
| `speed_kph` | Windowed ground speed in kilometres per hour. |
| `window_frames` | Number of observations in the window. |
| `calibration_id` | Calibration record used for the conversion. |

The existing analytics result should not change. Speed is an additional output
that can be added after the calibration record exists.

## 6. Validation

### 6.1 Geometry check

- Compute the reprojection error of every reference point in metres.
- Report the root-mean-square error and the maximum error.
- Check the holdout points separately from the fit points.
- Overlay a ground-plane grid on a frame and confirm that the grid follows the
  parking lines and the road surface.

Proposed acceptance defaults, to be confirmed after the first survey:

| Check | Proposed limit |
|---|---|
| Fit RMSE | <= 0.25 m |
| Holdout RMSE | <= 0.25 m |
| Holdout maximum error | <= 0.50 m |
| Maximum single-point residual | <= 2 x RMSE |

Reject the survey if a holdout point is far outside these limits and the cause
cannot be corrected.

### 6.2 Known-speed check

Use an independent pass at a known speed, for example a car at 20 km/h over a
measured 10 m section:

```text
expected_seconds = distance_m / (known_speed_kph / 3.6)
```

Compare the expected time with the measured time between the two ground
reference points. A walking pass at approximately 5 km/h is a second, slower
check.

Proposed acceptance defaults:

| Check | Proposed limit |
|---|---|
| Relative speed error | <= 10% |
| Absolute speed error | <= 1.5 km/h |
| Repeat survey difference | <= 1 km/h |

The known-speed check is a validation of the whole pipeline: reference points,
homography, frame rate and box bottom. It is not used to tune the tracker.

### 6.3 Clip-level check

Run the calibration on the evaluation clip without using model predictions for
the survey. Confirm that:

- A stationary object stays below the stationary threshold.
- A car moving across the calibrated area has a plausible speed profile.
- The speed does not jump when the object crosses a parking line.
- The speed is not reported when the object leaves the calibrated region.

## 7. Error sources

| Source | Effect | Mitigation |
|---|---|---|
| Box-bottom jitter | Frame-to-frame speed noise | Median window, minimum track length, ignore stationary tracks. |
| Interpolated annotation boxes | Drifting ground point | Keyframe every 10 frames as required by the annotation guide. |
| Lens distortion | Curved ground lines and edge bias | Undistort with camera intrinsics before calibration when available. |
| Non-planar ground | Height bias | Calibrate a flat area; exclude ramps, kerbs and raised surfaces. |
| Sparse reference points | Large error far from the points | Spread points over the object paths; add holdout points near the paths. |
| Extrapolation outside the surveyed area | Unbounded error | Restrict speed output to the calibrated polygon. |
| Wrong frame rate | Proportional speed error | Read fps from the container and record it in the manifest. |
| Occlusion or ID switch | Speed assigned to the wrong object | Reset the window on gaps and ID changes; evaluate with ground-truth IDs. |
| Rolling shutter or camera motion | Skew and changing homography | Use a fixed camera; recalibrate if the camera moves. |

## 8. Calibration record

Store one record per camera and clip combination, for example
`docs/week5_speed_calibration_video-2.json`. The record should contain:

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer | Record format version. |
| `calibration_id` | string | Unique ID used by speed results. |
| `clip` | string | Source clip name. |
| `camera_id` | string | Camera identity. |
| `image_width` | integer | Original frame width. |
| `image_height` | integer | Original frame height. |
| `fps` | number | Source frame rate. |
| `reference_points` | array | Point ID, pixel coordinates, world coordinates, role (`fit` or `holdout`) and description. |
| `homography` | array | Row-major 3x3 matrix mapping image to ground. |
| `validation` | object | Reprojection errors, known-speed result and repeatability result. |
| `calibrated_by` | string | Surveyor. |
| `date` | string | Survey date. |
| `notes` | string | Any caveats, including undistortion. |

The existing `docs/week3_calibration_video_1_exp5.json` records tracker
parameters and an assumed ground distance. It is not a homography record and
must not be used as one.

## 9. Per-clip plan

| Clip | Camera | Calibration |
|---|---|---|
| `video 2.mp4` | Record from the clip metadata | One survey of the visible ground plane. |
| `video 3.mp4` | Record from the clip metadata | One survey of the visible ground plane. |

If both clips come from the same fixed camera and the same view, one survey can
be shared. If the camera position, zoom or resolution differs, use a separate
survey and a separate record. Do not assume that two parking-lot clips share a
calibration.

Calibration uses only the raw video and the measured ground points. It must not
use detector output, tracker output or the annotation boxes.

## 10. Implementation handoff

When the calibration record exists, the implementation should:

1. Load the homography and frame rate from the calibration record.
2. Use `bbox_reference_point(track.bbox)` as the image point.
3. Convert the point to the ground plane and compute the windowed speed.
4. Emit `speed_mps`, `speed_kph`, `window_frames` and `calibration_id`.
5. Keep the existing line, zone, dwell and counting behaviour unchanged.
6. Add deterministic tests with a synthetic homography and known ground
   distances before using the method on evaluation clips.

The implementation is a follow-up. This document defines the method, the
reference-point rules and the validation limits that the implementation must
meet.
