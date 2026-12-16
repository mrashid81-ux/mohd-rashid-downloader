# Kaggle GPU: make scene images from text only (no personal photos). Faces are swapped in later, locally.
# Images come back as base64 in the log (kaggleusercontent host is blocked here). Edit the prompt list P.
import subprocess, base64, io, torch, time
subprocess.run("pip install -q -U diffusers transformers accelerate 2>&1 | tail -2", shell=True)
from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler
t0=time.time()
pipe=StableDiffusionXLPipeline.from_pretrained("SG161222/RealVisXL_V4.0",torch_dtype=torch.float16,variant="fp16").to("cuda")
pipe.scheduler=DPMSolverMultistepScheduler.from_config(pipe.scheduler.config,use_karras_sigmas=True)
pipe.vae.enable_tiling(); print('loaded',int(time.time()-t0),flush=True)
neg="ugly, deformed, extra limbs, extra fingers, bad hands, bad anatomy, blurry, lowres, text, watermark, cartoon, disfigured face, closed eyes, sunglasses"
P=[
 "top-down overhead photo of a young Indian couple lying on their backs on soft grass, heads touching side by side, both faces looking straight up at the camera, smiling softly, man with short black beard and moustache, woman with long black wavy hair spread on grass, red lipstick, pink kurta, night time, moonlight on faces, fireflies glowing around, cinematic romantic lighting, 85mm, sharp faces, highly detailed",
 "overhead shot, Indian couple lying together on a blanket in an open meadow at night, holding hands, faces visible looking up at camera and smiling, man with trimmed beard in white shirt, woman with long wavy black hair, warm fairy lights around, starry night, soft blue moonlight, dreamy romantic, photorealistic, detailed faces",
 "wide cinematic shot from behind of a couple lying on a hill on grass looking up at a breathtaking milky way galaxy full of stars, shooting star, night sky, silhouettes, romantic, ultra detailed, 9:16",
 "breathtaking night sky full of stars and milky way over a quiet meadow with fireflies, big glowing full moon, no people, cinematic, ultra detailed",
]
for i,p in enumerate(P):
    n=3 if i<2 else 2
    for s in range(n):
        g=torch.Generator("cuda").manual_seed(100+s*17+i)
        im=pipe(prompt=p,negative_prompt=neg,width=768,height=1344,num_inference_steps=30,guidance_scale=5.5,generator=g).images[0]
        b=io.BytesIO(); im.save(b,"JPEG",quality=93); d=base64.b64encode(b.getvalue()).decode()
        print(f"BEGIN p{i}_{s}.jpg",flush=True)
        for k in range(0,len(d),4000): print("B64:"+d[k:k+4000])
        print("END",flush=True)
print('total',int(time.time()-t0))
