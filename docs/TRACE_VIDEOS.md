# EDGEdb | Three recorded video digest mismatches

Video evidence (`planning/trace-videos.json`) · Archive integrity (`planning/source-integrity.json`) · Container comparisons (`planning/source-files.json`)

The fresh read covered all 671 embedded videos in each selected build. **All 671 agree across builds in file bytes by SHA-256, recorded archive digest and Bink frame directory.** In both builds 668 reproduce their recorded RDAR SHA-1. Three disagree, with the same actual and recorded values in both installations. The cause remains unresolved.

| Video | File bytes | Frame spans | Result against the recorded digest |
| --- | ---: | ---: | --- |
| `hidden_message.bk2` | 2,076,714,880 | 25,996 | Different |
| `stacked_planes_rgba.bk2` | 1,287,127,324 | 6,700 | Different |
| `music_video_credits.bk2` | 670,260,268 | 10,099 | Different |
| `er_braindance.bk2` | 459,833,348 | 5,500 | Matches, largest passing video |

These are the only three entries larger than 512 MiB among the 592,631 physical resources in 2.5 RedModFix and 592,669 in 2.51. The distribution leaves a gap between the largest matching video and the smallest exception. It cannot establish a precise cutoff or a reason for the mismatch.

## Where the files end

Each video occupies a single uncompressed archive segment. The stored length, decoded length, Bink length plus its eight-byte prefix and final frame boundary all agree. Each first frame follows its complete directory. Every frame offset increases and the largest frame agrees with its header. All 384,585 frame spans per build reproduced the earlier media index, including 42,795 spans in the three exceptions.

The neighboring bytes belong to the alignment space before the next archive segment or index. Each video starts at a 4,096-byte boundary. The following table gives the number of leading `D9` bytes and the number of zero bytes after them.

| Video | 2.5 RedModFix | 2.51 |
| --- | ---: | ---: |
| Hidden message | 0 + 2,176 | 0 + 2,176 |
| Stacked planes | 1,304 + 2,508 | 152 + 3,660 |
| Music credits | 304 + 676 | 32 + 948 |
| Braindance control | 2,216 + 1,876 | 2,216 + 1,876 |

Both expansion videos changed archive position and padding while keeping identical file contents and recorded digests. Among the 668 matching videos, 657 also have leading `D9` fill, ten have only zero fill and one ends exactly on a page boundary.

For the three exceptions and the matching control, the JSON includes ordinary SHA-1 checks of the header and directory, the frame region, complete 512 MiB transfer boundaries, the whole video, the video through any leading `D9` fill, and the full aligned span. None of the measured ranges reproduces the recorded value for the exceptions. The whole video remains the comparison used for archive integrity.

## What the evidence supports

The existing container inventory (`planning/source-files.json`) found complete matches for both affected 2.51 archives in two other same-build installations. The base video archive also matches across the two selected builds. The EP1 archive differs between builds, including the offsets and padding described above. The local GOG manifests (`planning/source-gog.json`) supply no independent publisher checksum for these clips.

The frame checks validate stored extents. They do not test playback, image decoding or the source files used by the packager. The matching local copies cannot establish the origin of the recorded differences. No checksums or files were replaced, and no exemption was added to the integrity check.

## Reproduce offline

The first command rereads the selected local archives and writes the report. The second repeats the same reads and compares the new evidence with the saved JSON. Each pass reads 36,439,574,848 bytes of videos across the two builds plus index data and page fill.

~~~powershell
python.exe tools/trace_videos.py
python.exe tools/trace_videos.py --check
python.exe -m unittest discover -s tests -p test_trace_videos.py
~~~

The per-catalog `videos` list contains each physical address and digest. The `exceptions` and `control` entries retain the raw RDAR digest and segment locations, frame counts, header data, last frame boundary, padding breakdown and measured ranges. The `containers` list cites the earlier complete-file fingerprints.
