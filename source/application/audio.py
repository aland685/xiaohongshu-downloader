from pathlib import Path

from ..translation import _

__all__ = ["Audio"]


class Audio:
    """使用 PyAV 将视频文件中的音频流提取为 MP3 文件。"""

    FORMAT = "mp3"
    CODEC = "mp3"
    RATE = 44100
    BIT_RATE = 192_000

    @classmethod
    def extract(
        cls,
        source: Path,
        target: Path,
    ) -> None:
        """提取视频文件的第一条音频流并写入 target。

        Args:
            source: 视频文件路径
            target: 输出 MP3 文件路径
        """
        try:
            import av
        except ImportError as error:
            raise RuntimeError(
                _("未安装 av 模块，请运行 pip install av 后重试")
            ) from error
        with av.open(str(source)) as input_:
            if not (streams := input_.streams.audio):
                raise ValueError(_("视频文件不包含音频流"))
            resampler = av.AudioResampler(
                format="fltp",
                layout="stereo",
                rate=cls.RATE,
            )
            with av.open(str(target), "w", format=cls.FORMAT) as output:
                stream = output.add_stream(cls.CODEC, rate=cls.RATE)
                stream.bit_rate = cls.BIT_RATE
                for frame in input_.decode(streams[0]):
                    frame.pts = None
                    for resampled in resampler.resample(frame):
                        for packet in stream.encode(resampled):
                            output.mux(packet)
                for packet in stream.encode(None):
                    output.mux(packet)
