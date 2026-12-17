"""Local Streamlit dashboard for the educational/research prototype."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import logging
from pathlib import Path
from typing import Any

import cv2
import pandas as pd
import streamlit as st

from src.camera import Camera, CameraUnavailableError, read_camera_frame
from src.config import DEFAULT_SETTINGS, DISCLAIMER, Settings
from src.database import Database
from src.preprocessing import load_image_from_bytes, write_image
from src.reference_import import import_approved_csv
from src.reports import export_csv, generate_pdf_report
from src.service import AnalysisOutcome, analyze_image


SETTINGS = DEFAULT_SETTINGS
SETTINGS.ensure_directories()
logging.basicConfig(
    filename=SETTINGS.log_dir / "blood_group_detector.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
LOGGER = logging.getLogger(__name__)


@st.cache_resource
def get_database() -> Database:
    database = Database(SETTINGS)
    database.initialize()
    return database


def _reset_analysis() -> None:
    for key in ("outcome", "input_image", "input_type", "input_bytes", "input_suffix"):
        st.session_state.pop(key, None)


def _stop_live_camera() -> None:
    """Release the USB device held by this Streamlit browser session."""
    camera = st.session_state.pop("live_camera", None)
    if isinstance(camera, Camera):
        camera.close()
    st.session_state.live_camera_active = False
    st.session_state.pop("live_camera_index", None)


def _live_camera(camera_index: int) -> Camera:
    """Return one persistent OpenCV capture object for the active live feed."""
    camera = st.session_state.get("live_camera")
    if not isinstance(camera, Camera) or camera.index != camera_index:
        if isinstance(camera, Camera):
            camera.close()
        camera = Camera(SETTINGS, camera_index)
        st.session_state.live_camera = camera
        st.session_state.live_camera_index = camera_index
    return camera


def _read_live_camera_frame(camera_index: int) -> Any:
    frame = _live_camera(camera_index).read()
    # Session State is the handoff between the auto-refreshing feed and capture buttons.
    st.session_state.camera_preview = frame.copy()
    return frame


def _render_live_camera_feed() -> None:
    """Refresh only the preview area; the rest of the dashboard remains responsive."""
    refresh_interval = 0.15 if st.session_state.get("live_camera_active", False) else None

    @st.fragment(run_every=refresh_interval)
    def live_feed_fragment() -> None:
        if not st.session_state.get("live_camera_active", False):
            st.info("Start the live feed to preview the selected USB camera.")
            return
        camera_index = int(st.session_state["live_camera_index"])
        try:
            frame = _read_live_camera_frame(camera_index)
        except CameraUnavailableError as error:
            _stop_live_camera()
            st.error(str(error))
            return
        st.image(
            _as_rgb(frame),
            caption=f"Live USB camera feed (index {camera_index})",
            use_container_width=True,
        )

    live_feed_fragment()


def _as_rgb(image: Any) -> Any:
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if getattr(image, "ndim", 0) == 3 else image


def _analyze(
    image: Any,
    input_type: str,
    payload: bytes | None = None,
    suffix: str = ".jpg",
    analysis_settings: Settings = SETTINGS,
) -> None:
    try:
        outcome = analyze_image(image, analysis_settings)
    except Exception as error:  # UI boundary: keep operator errors human-readable.
        LOGGER.exception("Analysis failed")
        st.error(f"Could not analyze this image: {error}")
        return
    st.session_state.outcome = outcome
    st.session_state.input_image = image
    st.session_state.input_type = input_type
    st.session_state.input_bytes = payload
    st.session_state.input_suffix = suffix
    st.success("Analysis completed. Review the evidence and save the audit record on the Analysis tab.")


def _save_current(database: Database) -> str:
    outcome: AnalysisOutcome = st.session_state.outcome
    image = st.session_state.input_image
    input_type = st.session_state.input_type
    test_id = database.next_test_id()
    suffix = st.session_state.get("input_suffix", ".jpg").lower()
    allowed_suffixes = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
    if suffix not in allowed_suffixes:
        suffix = ".jpg"

    raw_path = SETTINGS.raw_images_dir / f"{test_id}_original{suffix}"
    if input_type == "upload" and st.session_state.get("input_bytes"):
        # Uploaded input is copied byte-for-byte to preserve the original file.
        raw_path.write_bytes(st.session_state.input_bytes)
    else:
        write_image(raw_path, image)
    processed_path = SETTINGS.processed_images_dir / f"{test_id}_processed.png"
    annotated_path = SETTINGS.processed_images_dir / f"{test_id}_annotated.jpg"
    write_image(processed_path, outcome.preprocessed.normalized)
    write_image(annotated_path, outcome.preprocessed.annotated)
    roi_paths: dict[str, Path] = {}
    for reagent, roi in outcome.preprocessed.rois.items():
        roi_path = SETTINGS.processed_images_dir / f"{test_id}_{reagent}_roi.png"
        write_image(roi_path, roi)
        roi_paths[reagent] = roi_path

    database.save_analysis(
        test_id=test_id,
        input_type=input_type,
        sample_label=st.session_state.get("sample_label", ""),
        operator_label=st.session_state.get("operator_label", ""),
        notes=st.session_state.get("operator_notes", ""),
        outcome=outcome,
        image_paths={
            "original": raw_path,
            "processed": processed_path,
            "annotated": annotated_path,
        },
        roi_paths=roi_paths,
    )
    LOGGER.info("Saved test %s with status %s", test_id, outcome.classification.decision_status)
    return test_id


def _roi_settings_control() -> Settings:
    """Expose a recorded manual fallback without changing the global template."""
    use_manual = st.checkbox(
        "Use manual ROI calibration for this analysis",
        help="Use only when the fixed holder/template does not align. This creates a separate ROI-template version.",
    )
    if not use_manual:
        st.caption(f"ROI template: {SETTINGS.roi_template_version}")
        return SETTINGS
    st.warning("Manual coordinates should be calibrated with a known prepared sample before use.")
    template: dict[str, tuple[float, float, float, float]] = {}
    labels = {"anti_a": "Anti-A", "anti_b": "Anti-B", "anti_d": "Anti-D"}
    columns = st.columns(3)
    for column, reagent in zip(columns, ("anti_a", "anti_b", "anti_d")):
        default_x, default_y, default_w, default_h = SETTINGS.roi_template[reagent]
        with column:
            st.markdown(f"**{labels[reagent]} ROI**")
            x = st.number_input("x", 0.0, 0.95, default_x, 0.005, key=f"{reagent}-x")
            y = st.number_input("y", 0.0, 0.95, default_y, 0.005, key=f"{reagent}-y")
            width = st.number_input("width", 0.05, 1.0, default_w, 0.005, key=f"{reagent}-w")
            height = st.number_input("height", 0.05, 1.0, default_h, 0.005, key=f"{reagent}-h")
            if x + width > 1.0 or y + height > 1.0:
                st.error("x + width and y + height must each be no more than 1.0.")
            template[reagent] = (x, y, width, height)
    return replace(
        SETTINGS,
        roi_template=template,
        roi_template_version=f"{SETTINGS.roi_template_version}-manual",
    )


def render_new_test() -> None:
    st.subheader("New test")
    st.caption("Capture a prepared/simulated sample or upload a local image. No image is sent off-device.")
    st.text_input("Prepared-sample label (optional)", key="sample_label", max_chars=100)
    st.text_input("Operator label (optional)", key="operator_label", max_chars=100)
    st.text_area("Operator notes (optional)", key="operator_notes", max_chars=1000)
    analysis_settings = _roi_settings_control()
    source = st.radio("Input method", ("Upload local image", "USB camera"), horizontal=True)

    if source == "Upload local image":
        if st.session_state.get("live_camera_active", False):
            _stop_live_camera()
        uploaded = st.file_uploader(
            "Choose image", type=["jpg", "jpeg", "png", "bmp", "tif", "tiff"]
        )
        if uploaded:
            payload = uploaded.getvalue()
            try:
                preview = load_image_from_bytes(payload)
                st.image(_as_rgb(preview), caption=f"Upload preview: {uploaded.name}", use_container_width=True)
                if st.button("Analyze uploaded image", type="primary"):
                    _analyze(
                        preview,
                        "upload",
                        payload,
                        Path(uploaded.name).suffix,
                        analysis_settings,
                    )
            except ValueError as error:
                st.error(str(error))
        return

    camera_index = int(st.number_input("USB camera index", min_value=0, max_value=10, value=SETTINGS.camera_index))
    camera_analysis_settings = replace(analysis_settings, camera_index=camera_index)

    if (
        st.session_state.get("live_camera_active", False)
        and st.session_state.get("live_camera_index") != camera_index
    ):
        _stop_live_camera()

    left, middle, right, fourth = st.columns(4)
    if left.button("Start live feed", disabled=st.session_state.get("live_camera_active", False)):
        try:
            _read_live_camera_frame(camera_index)
            st.session_state.live_camera_active = True
        except CameraUnavailableError as error:
            st.error(str(error))
    if middle.button("Stop live feed", disabled=not st.session_state.get("live_camera_active", False)):
        _stop_live_camera()
        st.info("Live camera feed stopped and the USB camera was released.")
    if right.button("Manual capture now"):
        try:
            if st.session_state.get("live_camera_active", False):
                frame = _read_live_camera_frame(camera_index)
            else:
                frame = read_camera_frame(SETTINGS, camera_index)
                st.session_state.camera_preview = frame
            _analyze(frame, "camera", analysis_settings=camera_analysis_settings)
        except CameraUnavailableError as error:
            st.error(str(error))
    if fourth.button(f"Countdown capture ({SETTINGS.capture_countdown_seconds}s)"):
        try:
            with st.spinner("Capturing from USB camera..."):
                if st.session_state.get("live_camera_active", False):
                    camera = _live_camera(camera_index)
                    frame = camera.capture_after_countdown()
                else:
                    with Camera(SETTINGS, camera_index) as camera:
                        frame = camera.capture_after_countdown()
            st.session_state.camera_preview = frame
            _analyze(frame, "camera", analysis_settings=camera_analysis_settings)
        except CameraUnavailableError as error:
            st.error(str(error))
    _render_live_camera_feed()

    frame = st.session_state.get("camera_preview")
    if frame is not None and st.button("Analyze current frame", type="primary"):
        _analyze(frame.copy(), "camera", analysis_settings=camera_analysis_settings)


def render_analysis(database: Database) -> None:
    st.subheader("Analysis")
    outcome: AnalysisOutcome | None = st.session_state.get("outcome")
    if outcome is None:
        st.info("Analyze a camera frame or a local upload to see reaction evidence here.")
        return

    left, right = st.columns(2)
    with left:
        st.image(_as_rgb(outcome.preprocessed.original), caption="Original image", use_container_width=True)
    with right:
        st.image(_as_rgb(outcome.preprocessed.annotated), caption="Fixed Anti-A / Anti-B / Anti-D ROIs", use_container_width=True)

    quality = outcome.preprocessed.quality
    if quality.status == "fail":
        st.error(f"Image quality: FAIL. {' '.join(quality.messages)}")
    elif quality.status == "warning":
        st.warning(f"Image quality: WARNING. {' '.join(quality.messages)}")
    else:
        st.success("Image quality: PASS.")
    st.caption(
        f"Brightness: {quality.brightness:.1f} | Focus variance: {quality.focus_variance:.1f} | "
        f"ROI template: {outcome.preprocessed.roi_template_version}"
    )

    columns = st.columns(3)
    for column, reagent in zip(columns, ("anti_a", "anti_b", "anti_d")):
        observation = outcome.observations[reagent]
        with column:
            st.markdown(f"#### {reagent.replace('_', '-').upper()}")
            st.image(outcome.preprocessed.rois[reagent], clamp=True, use_container_width=True)
            state = observation.decision.upper()
            if observation.decision == "positive":
                st.success(state)
            elif observation.decision == "negative":
                st.info(state)
            else:
                st.error(state)
            st.metric("Agglutination score", f"{observation.score:.3f}")
            st.caption(f"Prototype confidence: {observation.confidence:.2f}")
            with st.expander("Feature evidence"):
                st.json(observation.features)
                st.caption(observation.message)

    result = outcome.classification
    st.divider()
    if result.decision_status == "accepted":
        st.success(f"Blood group: {result.blood_group} | Prototype confidence: {result.confidence:.2f}")
    elif result.decision_status == "review":
        st.warning(
            f"Blood group: {result.blood_group} | Prototype confidence: {result.confidence:.2f} | "
            "Status: REVIEW"
        )
    else:
        st.error("No blood-group result. Status: INVALID.")
    st.caption(result.message)

    label = "Save result and audit record" if result.decision_status != "invalid" else "Save invalid audit record"
    if st.button(label, type="primary"):
        try:
            test_id = _save_current(database)
            st.success(f"Saved locally as {test_id}. It is now available in History and Reports.")
        except Exception as error:
            LOGGER.exception("Could not save analysis")
            st.error(f"Could not save this record: {error}")


def render_history(database: Database) -> None:
    st.subheader("History")
    filters = st.columns(3)
    search = filters[0].text_input("Search test ID / label")
    status = filters[1].selectbox("Status", ("all", "accepted", "review", "invalid"))
    group = filters[2].selectbox("Detected group", ("all", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"))
    history = database.list_history(search=search, status=status, blood_group=group)
    if not history:
        st.info("No matching saved tests.")
        return
    st.dataframe(pd.DataFrame(history), use_container_width=True, hide_index=True)
    test_id = st.selectbox("Open saved test", [str(row["test_id"]) for row in history])
    detail = database.get_test_detail(test_id)
    if detail is None:
        st.error("The selected record could not be reopened.")
        return
    st.markdown(f"#### {test_id} - {detail['blood_group'] or 'No group'}")
    image_map = {item["image_kind"]: item["path"] for item in detail["images"]}
    images = st.columns(2)
    for column, kind in zip(images, ("original", "annotated")):
        if kind in image_map:
            path = database.safe_data_path(image_map[kind])
            if path.exists():
                column.image(str(path), caption=kind.capitalize(), use_container_width=True)
            else:
                column.warning(f"Referenced {kind} image is missing; the record remains intact.")
    st.dataframe(pd.DataFrame(detail["observations"]), use_container_width=True, hide_index=True)
    if detail["decision_status"] != "invalid":
        st.markdown("##### Append a review decision")
        reviewer = st.text_input("Reviewer label", key=f"reviewer-{test_id}")
        review_notes = st.text_area("Review notes", key=f"review-notes-{test_id}")
        review_action = st.selectbox("Review action", ("reviewed", "accepted"), key=f"review-action-{test_id}")
        confirm = st.checkbox(
            "I have reviewed the stored image, quality status, and feature evidence.",
            key=f"confirm-{test_id}",
        )
        if st.button("Append review", key=f"append-{test_id}", disabled=not confirm):
            try:
                database.add_review(test_id, reviewer, review_action, review_notes)
                st.success("Review action appended; original observations and result were not changed.")
            except Exception as error:
                st.error(f"Could not save review: {error}")


def render_reports(database: Database) -> None:
    st.subheader("Reports")
    history = database.list_history(limit=10_000)
    if not history:
        st.info("Save at least one test before exporting.")
        return
    all_ids = [str(row["test_id"]) for row in history]
    selected = st.multiselect("Tests to include in CSV", all_ids, default=all_ids)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if st.button("Create CSV export"):
        path = export_csv(database, SETTINGS.exports_dir / f"blood_group_history_{timestamp}.csv", selected)
        st.success(f"Created local CSV: {path.name}")
        st.download_button("Download CSV", path.read_bytes(), file_name=path.name, mime="text/csv")

    pdf_test = st.selectbox("Test for PDF project record", all_ids)
    if st.button("Generate PDF report"):
        try:
            path = generate_pdf_report(
                database, pdf_test, SETTINGS.exports_dir / f"{pdf_test}_report.pdf"
            )
            st.success(f"Created local PDF: {path.name}")
            st.download_button("Download PDF", path.read_bytes(), file_name=path.name, mime="application/pdf")
        except Exception as error:
            LOGGER.exception("PDF report failed")
            st.error(f"Could not generate the PDF report: {error}")


def render_reference_data(database: Database) -> None:
    st.subheader("Offline reference data")
    st.caption("Import only locally saved, reviewer-approved CSV data. The dashboard has no web search or API calls.")
    upload = st.file_uploader("Approved reference CSV", type=["csv"], key="reference-csv")
    if upload and st.button("Import approved reference CSV"):
        destination = SETTINGS.reference_imports_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{Path(upload.name).name}"
        try:
            destination.write_bytes(upload.getvalue())
            source_id, inserted, manifest = import_approved_csv(database, destination)
            st.success(f"Imported {inserted} new records from source {source_id}. Manifest: {manifest.name}")
        except Exception as error:
            st.error(f"Reference import rejected: {error}")
    sources = database.reference_sources()
    if sources:
        st.markdown("##### Imported sources")
        st.dataframe(pd.DataFrame(sources), use_container_width=True, hide_index=True)
        records = database.reference_records()
        if records:
            st.markdown("##### Reference records")
            st.dataframe(pd.DataFrame(records), use_container_width=True, hide_index=True)
    else:
        st.info("No approved offline reference data has been imported.")


def main() -> None:
    st.set_page_config(page_title="Blood Group Detector", page_icon="🧪", layout="wide")
    database = get_database()
    st.title("Automated Blood Group Detection System")
    st.warning(DISCLAIMER)
    st.caption(
        "Offline prototype: OpenCV + NumPy processing, SQLite persistence, and local CSV/PDF outputs. "
        "No web APIs or runtime network access are used."
    )
    with st.sidebar:
        st.header("Configuration")
        st.code(
            f"Pipeline: {SETTINGS.pipeline_version}\n"
            f"Config: {SETTINGS.config_version}\n"
            f"ROI template: {SETTINGS.roi_template_version}\n"
            f"Database: {SETTINGS.database_path.name}",
            language=None,
        )
        if st.button("Clear unsaved analysis"):
            _reset_analysis()
            st.rerun()
    new_test, analysis, history, reports, references = st.tabs(
        ["New test", "Analysis", "History", "Reports", "Reference data"]
    )
    with new_test:
        render_new_test()
    with analysis:
        render_analysis(database)
    with history:
        render_history(database)
    with reports:
        render_reports(database)
    with references:
        render_reference_data(database)


if __name__ == "__main__":
    main()

