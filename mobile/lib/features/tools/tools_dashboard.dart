import 'package:flutter/material.dart';

import '../../core/theme/videl_theme.dart';
import '../downloader/downloader_page.dart';
import 'batch_tools.dart';
import 'collage_page.dart';
import 'qr_page.dart';
import 'tool_pages.dart';

class _Tool {
  const _Tool(this.icon, this.title, this.subtitle, this.builder, this.color);
  final IconData icon;
  final String title;
  final String subtitle;
  final WidgetBuilder builder;
  final Color color;
}

// Colours match the desktop app (_TOOL_COLOR) and the web app (META), so a tool
// looks the same everywhere.
final _tools = <_Tool>[
  _Tool(Icons.cloud_download_rounded, 'Downloader', 'Videos and music from links',
      (_) => const DownloaderPage(), const Color(0xFF3B82F6)),
  _Tool(Icons.content_cut_rounded, 'Trim', 'Cut a clip from a video or song',
      (_) => const TrimPage(), const Color(0xFFF97316)),
  _Tool(Icons.crop_rounded, 'Crop', 'Keep part of the picture',
      (_) => const CropPage(), const Color(0xFFFB923C)),
  _Tool(Icons.swap_horiz_rounded, 'Convert', 'Video, audio or image to another format',
      (_) => const ConvertPage(), const Color(0xFF22D3EE)),
  _Tool(Icons.compress_rounded, 'Compress', 'Make videos smaller to share',
      (_) => const CompressPage(), const Color(0xFF22C55E)),
  _Tool(Icons.merge_rounded, 'Merge', 'Join clips into one video',
      (_) => const MergePage(), const Color(0xFFA855F7)),
  _Tool(Icons.dashboard_customize_rounded, 'Collage', 'Photos and videos on one canvas',
      (_) => const CollagePage(), const Color(0xFFE879F9)),
  _Tool(Icons.volume_off_rounded, 'Mute', 'Remove the sound from a video',
      (_) => const MutePage(), const Color(0xFFEC4899)),
  _Tool(Icons.audio_file_rounded, 'Extract Audio', 'Save a video\'s sound as MP3',
      (_) => const ExtractAudioPage(), const Color(0xFF22C55E)),
  _Tool(Icons.gif_box_rounded, 'GIF', 'Turn a moment into a GIF',
      (_) => const GifPage(), const Color(0xFFFACC15)),
  _Tool(Icons.image_outlined, 'Frame Grab', 'Save a still from a video',
      (_) => const FrameGrabPage(), const Color(0xFF8B5CF6)),
  _Tool(Icons.palette_rounded, 'Colour Palette', 'The main colours of an image',
      (_) => const PalettePage(), const Color(0xFFF43F5E)),
  _Tool(Icons.branding_watermark_rounded, 'Watermark', 'Your name or logo text on videos and photos',
      (_) => const WatermarkPage(), const Color(0xFF0E7490)),
  _Tool(Icons.privacy_tip_rounded, 'Metadata Scrubber', 'Remove location and hidden details',
      (_) => const ScrubPage(), const Color(0xFF7C3AED)),
  _Tool(Icons.qr_code_2_rounded, 'QR Generator', 'Codes for text, links and images',
      (_) => const QrPage(), const Color(0xFF2563EB)),
];

class ToolsDashboard extends StatelessWidget {
  const ToolsDashboard({super.key});

  @override
  Widget build(BuildContext context) {
    return GridView.builder(
      padding: const EdgeInsets.all(16),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
        childAspectRatio: 0.95,
      ),
      itemCount: _tools.length,
      itemBuilder: (ctx, i) {
        final t = _tools[i];
        return _ToolCard(tool: t);
      },
    );
  }
}

class _ToolCard extends StatelessWidget {
  const _ToolCard({required this.tool});
  final _Tool tool;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: VidelColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: VidelColors.border),
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: () => Navigator.push(
              context, MaterialPageRoute(builder: tool.builder)),
          borderRadius: BorderRadius.circular(16),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Container(
                  width: 42,
                  height: 42,
                  decoration: BoxDecoration(
                    color: tool.color.withOpacity(0.18),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: tool.color.withOpacity(0.4)),
                  ),
                  child: Icon(tool.icon, color: tool.color, size: 22),
                ),
                const SizedBox(height: 8),
                Text(tool.title,
                    style: const TextStyle(
                        fontSize: 15, fontWeight: FontWeight.w700)),
                Text(tool.subtitle,
                    maxLines: 2,
                    style: const TextStyle(
                        color: VidelColors.textSecondary, fontSize: 11)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
