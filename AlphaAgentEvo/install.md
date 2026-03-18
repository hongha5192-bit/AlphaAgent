```
# Create conda env
conda create -n verl python==3.10
conda activate verl


# Install verl
git clone https://github.com/volcengine/verl.git
cd verl
USE_MEGATRON=0 bash scripts/install_vllm_sglang_mcore.sh
pip install --no-deps -e .
```