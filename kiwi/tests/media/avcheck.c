// Small ARMv7 device test. Chromium disables FFmpeg's file protocol, so
// use custom I/O and the same embedded demuxers/decoders as the browser.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <zlib.h>

#include "libavcodec/avcodec.h"
#include "libavformat/avformat.h"
#include "libavutil/mem.h"

static int read_packet(void *context, uint8_t *data, int size) {
  int read = fread(data, 1, size, context);
  return read ? read : AVERROR_EOF;
}

int main(int argc, char **argv) {
  if (argc != 2 && argc != 3) return 2;
  const int full_size = argc == 3;
  const int width = full_size ? 854 : 64;
  const int height = full_size ? 480 : 48;
  FILE *file = fopen(argv[1], "rb");
  if (!file) return 3;

  AVFormatContext *format = avformat_alloc_context();
  uint8_t *buf = av_malloc(32768);
  if (!format || !buf) return 4;
  AVIOContext *io = avio_alloc_context(buf, 32768, 0, file, read_packet, NULL, NULL);
  if (!io) return 5;
  format->pb = io;
  format->flags |= AVFMT_FLAG_CUSTOM_IO;
  if (avformat_open_input(&format, NULL, NULL, NULL) < 0 ||
      avformat_find_stream_info(format, NULL) < 0 ||
      format->nb_streams != 2)
    return 6;

  AVCodecContext *decoders[2] = {NULL, NULL};
  for (unsigned i = 0; i < 2; ++i) {
    const AVCodecParameters *params = format->streams[i]->codecpar;
    const AVCodec *codec = avcodec_find_decoder(params->codec_id);
    if (!codec) return 7;
    decoders[i] = avcodec_alloc_context3(codec);
    if (!decoders[i] || avcodec_parameters_to_context(decoders[i], params) < 0)
      return 8;
    // Match the normal browser H.264 decoder on a four-core 480p phone.
    decoders[i]->thread_count = params->codec_id == AV_CODEC_ID_H264 ? 2 : 1;
    decoders[i]->thread_type = FF_THREAD_FRAME | FF_THREAD_SLICE;
    if (avcodec_open2(decoders[i], codec, NULL) < 0) return 9;
  }

  AVPacket *packet = av_packet_alloc();
  AVFrame *frame = av_frame_alloc();
  if (!packet || !frame) return 10;
  int frames = 0;
  int samples = 0;
  double energy = 0;
  uLong checksum = crc32(0L, Z_NULL, 0);
  // Drain both decoders at EOF. Frame threading and reordered H.264 frames
  // can leave pictures queued after the last input packet.
  for (int drain = 0; drain < 2;) {
    int status = drain ? AVERROR_EOF : av_read_frame(format, packet);
    if (status < 0 && status != AVERROR_EOF) return 11;
    int flushing = status == AVERROR_EOF;
    AVCodecContext *ctx = decoders[flushing ? drain++ : packet->stream_index];
    if (avcodec_send_packet(ctx, flushing ? NULL : packet) < 0) return 11;
    while ((status = avcodec_receive_frame(ctx, frame)) == 0) {
      if (ctx->codec_id == AV_CODEC_ID_H264) {
        if (frame->width != width || frame->height != height ||
            frame->format != AV_PIX_FMT_YUV420P || abs(frame->data[0][0] - 81) > 2)
          return 12;
        // Hash visible Y, U and V bytes in display order, excluding stride padding.
        for (int plane = 0; plane < 3; ++plane) {
          int shift = plane ? 1 : 0;
          for (int y = 0; y < (height >> shift); ++y) {
            checksum = crc32(checksum, frame->data[plane] + y * frame->linesize[plane],
                             width >> shift);
          }
        }
        ++frames;
      } else if (ctx->codec_id == AV_CODEC_ID_AAC) {
        if (frame->sample_rate != 44100 || frame->ch_layout.nb_channels != 1 ||
            frame->format != AV_SAMPLE_FMT_FLTP)
          return 13;
        const float *channel = (float *)frame->data[0];
        for (int i = 0; i < frame->nb_samples; ++i)
          energy += channel[i] * channel[i];
        samples += frame->nb_samples;
      }
    }
    if (status != (flushing ? AVERROR_EOF : AVERROR(EAGAIN))) return 15;
    av_packet_unref(packet);
  }
  printf("H.264 frames %d, AAC samples %d, signal energy %.2f\n", frames, samples, energy);
  printf("Decoded %dx%d YUV420P CRC32 %08lx\n", width, height, checksum);
  av_frame_free(&frame);
  av_packet_free(&packet);
  for (int i = 0; i < 2; ++i) avcodec_free_context(&decoders[i]);
  avformat_close_input(&format);
  av_freep(&io->buffer);
  avio_context_free(&io);
  fclose(file);
  if (full_size && checksum != strtoul(argv[2], NULL, 16)) return 16;
  return frames == (full_size ? 24 : 5) && samples >= 43000 && samples < 47000 &&
         energy > 1 ? 0 : 14;
}
