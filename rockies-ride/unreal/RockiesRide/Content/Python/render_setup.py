"""Builds one Movie Render Queue job and saves it as a queue manifest that
UnrealEditor-Cmd -game -MoviePipelineConfig=... can render.

Run by the render worker (pipeline/render.py) as a commandlet:
  UnrealEditor-Cmd.exe RockiesRide.uproject -run=pythonscript -script=".../render_setup.py"
with the environment variable RIDE_JOB pointing to a JSON job file:
  {"sequence": "/Game/Ride/Sequences/Stretch_03", "map": "/Game/Ride/Maps/Icefields",
   "start": 1200, "end": 3000, "width": 3840, "height": 2160, "temporal_samples": 8,
   "warmup": 64, "output_dir": "C:/.../build/frames/full_s03_c001", "result": "C:/.../job_result.json"}
"""
import json
import os
import shutil

import unreal

job_file = os.environ.get("RIDE_JOB")
with open(job_file, encoding="utf-8") as f:
    J = json.load(f)


def setp(obj, name, value):
    try:
        obj.set_editor_property(name, value)
    except Exception as e:  # noqa: BLE001
        unreal.log_warning("[RockiesRide] %s.%s not set (%s)" % (obj.get_class().get_name(), name, e))


queue = unreal.new_object(unreal.MoviePipelineQueue)
job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
job.job_name = os.path.basename(J["output_dir"])
job.sequence = unreal.SoftObjectPath(J["sequence"] + "." + J["sequence"].split("/")[-1])
job.map = unreal.SoftObjectPath(J["map"] + "." + J["map"].split("/")[-1])
cfg = job.get_configuration()

out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
setp(out, "output_directory", unreal.DirectoryPath(J["output_dir"].replace("\\", "/")))
setp(out, "file_name_format", "{sequence_name}.{frame_number}")
setp(out, "output_resolution", unreal.IntPoint(J["width"], J["height"]))
setp(out, "use_custom_frame_rate", True)
setp(out, "output_frame_rate", unreal.FrameRate(30, 1))
setp(out, "use_custom_playback_range", True)
setp(out, "custom_start_frame", int(J["start"]))
setp(out, "custom_end_frame", int(J["end"]))
setp(out, "zero_pad_frame_numbers", 6)
setp(out, "override_existing_output", True)
setp(out, "flush_disk_writes_per_shot", True)

cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)

aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
setp(aa, "spatial_sample_count", 1)
setp(aa, "temporal_sample_count", int(J["temporal_samples"]))
setp(aa, "override_anti_aliasing", True)
setp(aa, "anti_aliasing_method", unreal.AntiAliasingMethod.AAM_NONE if J["temporal_samples"] >= 4
     else unreal.AntiAliasingMethod.AAM_TSR)
setp(aa, "use_camera_cut_for_warm_up", False)
setp(aa, "engine_warm_up_count", int(J["warmup"]))
setp(aa, "render_warm_up_count", 32)
setp(aa, "render_warm_up_frames", True)

# Very light, real (accumulated) motion blur: shutter angle from the post-process amount
cam = cfg.find_or_add_setting_by_class(unreal.MoviePipelineCameraSetting)
setp(cam, "shutter_timing", unreal.MoviePipelineShutterTiming.FRAME_CENTER)
setp(cam, "override_camera_shutter", True)
setp(cam, "shutter_angle", 360.0 * float(J.get("motion_blur", 0.15)))

game = cfg.find_or_add_setting_by_class(unreal.MoviePipelineGameOverrideSetting)
setp(game, "cinematic_quality_settings", True)
setp(game, "texture_streaming", unreal.MoviePipelineTextureStreamingMethod.DISABLED)
setp(game, "use_lod_zero", False)
setp(game, "disable_hlo_ds", True)
setp(game, "flush_grass_streaming", True)
setp(game, "flush_streaming_managers", True)

cv = cfg.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
CVARS = {
    "r.MotionBlurQuality": 0 if J["temporal_samples"] > 1 else 4,   # accumulation gives the blur
    "r.ViewDistanceScale": 4,
    "foliage.LODDistanceScale": 3,
    "grass.DensityScale": 1,
    "grass.CullDistanceScale": 1.5,
    "r.Shadow.Virtual.ResolutionLodBiasDirectional": -1.5,
    "r.Lumen.ScreenProbeGather.DownsampleFactor": 8,
    "r.Lumen.TraceMeshSDFs.Allow": 1,
    "r.Lumen.Reflections.DownsampleFactor": 1,
    "r.VolumetricCloud.ViewRaySampleMaxCount": 1024,
    "r.SkyAtmosphere.SampleCountMax": 64,
    "r.Nanite.MaxPixelsPerEdge": 0.5,
    "r.Tonemapper.Sharpen": 0.4,
}
for k, v in CVARS.items():
    try:
        cv.add_or_update_console_variable(k, float(v))
    except Exception:  # noqa: BLE001  (UE 5.3 and older)
        try:
            cv.console_variables[k] = float(v)
        except Exception as e:  # noqa: BLE001
            unreal.log_warning("[RockiesRide] cvar %s not set: %s" % (k, e))

res = unreal.MoviePipelineEditorLibrary.save_queue_to_manifest_file(queue)
manifest = res[0] if isinstance(res, (tuple, list)) else res
manifest = str(manifest)
if not os.path.isabs(manifest):
    manifest = os.path.join(unreal.Paths.project_saved_dir(), manifest)
# keep a copy next to the job so it survives the next setup run
dst = os.path.splitext(job_file)[0] + ".utxt"
shutil.copyfile(manifest, dst)
with open(J["result"], "w", encoding="utf-8") as f:
    json.dump({"manifest": os.path.abspath(dst), "ok": True}, f)
unreal.log("[RockiesRide] render job ready: " + dst)
