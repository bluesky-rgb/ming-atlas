"""woff2 字体要用 brotli 压缩/解压。装了 brotli 模块就用它；没装时借用 Node 自带的 zlib.brotli（build.py 本来就要 Node）。
只需 import 本模块一次。"""
import sys, subprocess, types
try:
    import brotli  # noqa: F401  woff2 用 brotli 压缩
except ImportError:  # 没装 brotli 模块时借用 Node 自带的 brotli（build.py 本来就要 Node）
    _JS = ("const z=require('zlib');const b=Buffer.concat([]);let c=[];process.stdin.on('data',d=>c.push(d)).on('end',()=>{const i=Buffer.concat(c);"
           "process.stdout.write(process.argv[1]==='d'?z.brotliDecompressSync(i):z.brotliCompressSync(i,{params:{[z.constants.BROTLI_PARAM_MODE]:+process.argv[2],"
           "[z.constants.BROTLI_PARAM_QUALITY]:11,[z.constants.BROTLI_PARAM_SIZE_HINT]:i.length}}))})")
    def _run(arg, data, mode=0):
        return subprocess.run(['node', '-e', _JS, arg, str(mode)], input=data, capture_output=True, check=True).stdout
    brotli = types.ModuleType('brotli'); brotli.MODE_GENERIC, brotli.MODE_TEXT, brotli.MODE_FONT = 0, 1, 2
    brotli.compress = lambda data, mode=0, quality=11, lgwin=22, lgblock=0: _run('c', bytes(data), mode)
    brotli.decompress = lambda data: _run('d', bytes(data))
    class _Decompressor:  # 新版 fontTools 用流式解压：一次性解完即可
        def __init__(self): self._done = False
        def process(self, data, output_buffer_limit=None): self._done = True; return brotli.decompress(data)
        def is_finished(self): return self._done
        def can_accept_more_data(self): return True
    brotli.Decompressor = _Decompressor
    brotli.error = Exception; sys.modules['brotli'] = brotli
