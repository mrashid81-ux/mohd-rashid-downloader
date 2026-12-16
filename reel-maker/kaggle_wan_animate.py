# Kaggle GPU (free T4) script: Wan2.2-Animate-2 character animation.
# Upload a PRIVATE Kaggle dataset with clipA.mp4/refA.png (and B), attach it, run with GPU + internet.
# refX.png = the person's cut-out placed on the scene background; clipX.mp4 = the reel shot that gives the motion.
# Output /kaggle/working/outX.mp4 (640x352, 15 fps). Edit P to describe the person and scene.
import subprocess, os, sys, glob, time
def sh(c): print('$',c,flush=True); subprocess.run(c,shell=True)
sh("pip install -q git+https://github.com/modelscope/DiffSynth-Studio.git modelscope huggingface_hub hf_xet 2>&1 | tail -3")
sh("F=$(python3 -c 'import diffsynth,os;print(os.path.dirname(diffsynth.__file__))')/core/attention/flex_attention.py; sed -i 's/score_mod=score_mod)$/score_mod=score_mod, kernel_options={\"BLOCK_M\":32,\"BLOCK_N\":32,\"num_stages\":1,\"num_warps\":4})/' $F; grep -n kernel_options $F")
sh("nvidia-smi --query-gpu=name,memory.total --format=csv; free -g; df -h /tmp | tail -1")
os.environ['DIFFSYNTH_MODEL_BASE_PATH']='/tmp/models'; os.environ['DIFFSYNTH_DOWNLOAD_SOURCE']='HuggingFace'
import torch
torch.backends.cuda.enable_flash_sdp(False); torch.backends.cuda.enable_math_sdp(False)
from PIL import Image
from diffsynth.utils.data import save_video, VideoData
from diffsynth.pipelines.wan_video import WanVideoPipeline, ModelConfig
from diffsynth.core.quant import QuantizeConfig
D=glob.glob('/kaggle/input/**/clipA.mp4',recursive=True)[0].rsplit('/',1)[0]; print('data',D,flush=True)
h16=torch.float16; dt=h16
vd={"offload_dtype":"disk","offload_device":"disk","onload_dtype":"disk","onload_device":"disk","preparing_dtype":h16,"preparing_device":"cuda","computation_dtype":h16,"computation_device":"cuda"}
vc={"offload_dtype":dt,"offload_device":"cpu","onload_dtype":dt,"onload_device":"cpu","preparing_dtype":dt,"preparing_device":"cuda","computation_dtype":dt,"computation_device":"cuda"}
M="Wan-AI/Wan2.2-Animate-2-14B"; t0=time.time()
pipe=WanVideoPipeline.from_pretrained(torch_dtype=h16,device="cuda",model_configs=[
 ModelConfig(model_id=M,origin_file_pattern="wan_animate_2/wan_animate_2_bf16_distillation.safetensors",**vd),
 ModelConfig(model_id=M,origin_file_pattern="videomodel/Wan-AI/models_t5_umt5-xxl-enc-bf16.pth",**vc),
 ModelConfig(model_id=M,origin_file_pattern="videomodel/Wan-AI/models_clip_open-clip-xlm-roberta-large-vit-huge-14.pth",**vc),
 ModelConfig(model_id="Wan-AI/Wan2.1-T2V-14B",origin_file_pattern="Wan2.1_VAE.pth",**vc)],
 tokenizer_config=ModelConfig(model_id=M,origin_file_pattern="videomodel/Wan-AI/umt5-xxl/"), redirect_common_files=False,
 vram_limit=torch.cuda.mem_get_info("cuda")[1]/(1024**3)-6)
print('loaded',int(time.time()-t0),'s',flush=True); sh("free -g")
P="人物外观描述：一名长黑发女性。背景描述：日落时分的天空。"  # person + background description
for n in ['A','B']:
    t0=time.time()
    vid=VideoData(f'{D}/clip{n}.mp4').raw_data()[::2]
    N=min(41,((len(vid)-1)//4)*4+1); vid=vid[:N]
    out=pipe(prompt=P,animate2_prompt_ref="视频中的人在做动作，背景静止",animate2_reference_image=Image.open(f'{D}/ref{n}.png').convert('RGB'),
        animate2_reference_video=vid,kv_compress_config=[{"method":"entropack","target_bpp":6.0}],animate2_log_scale=-1.3,
        num_frames=N,height=352,width=640,num_inference_steps=10,cfg_scale=1.0,seed=0,tiled=True)
    save_video(out,f'/kaggle/working/out{n}.mp4',fps=15,quality=8); print('done',n,N,int(time.time()-t0),'s',flush=True)
