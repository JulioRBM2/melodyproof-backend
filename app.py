"""
🎵 MELODYPROOF - BACKEND V3.0 (PRODUCTO)
Con DTW, especificación formal, contorno explícito, hash fuerte y output para PDF
"""
from flask import Flask, request, jsonify
from flask_cors import CORS
import librosa
import numpy as np
import hashlib
import json
from datetime import datetime, timezone
import os
from scipy.ndimage import median_filter
from scipy.spatial.distance import euclidean
from fastdtw import fastdtw
from scipy.interpolate import interp1d

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

MELODIC_CODE_SPEC = {
    'version': '1.0',
    'interval_tolerance': 1,
    'pitch_smooth_window': 5,
    'min_note_duration': 0.15,
    'outlier_threshold': 12,
    'standard_durations': [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0],
    'rhythm_thresholds': {'S': 0.6, 'M': 1.5, 'L': 999},
    'min_points_for_comparison': 10
}

class PitchSmoother:
    def __init__(self, window_size=5, tolerance=0.5):
        self.window_size = window_size
        self.tolerance = tolerance
    
    def smooth(self, midi_notes):
        if len(midi_notes) < self.window_size:
            return midi_notes
        smoothed = median_filter(midi_notes, size=self.window_size)
        return smoothed.astype(int).tolist()
    
    def quantize(self, midi_notes):
        return [int(round(note)) for note in midi_notes]
    
    def remove_outliers(self, midi_notes, threshold=12):
        if len(midi_notes) < 2:
            return midi_notes
        cleaned = [midi_notes[0]]
        for i in range(1, len(midi_notes)):
            diff = abs(midi_notes[i] - midi_notes[i-1])
            if diff <= threshold:
                cleaned.append(midi_notes[i])
            else:
                cleaned.append(cleaned[-1])
        return cleaned

class IntervalCalculator:
    def __init__(self, tolerance_semitones=1):
        self.tolerance = tolerance_semitones
    
    def calculate(self, midi_notes):
        if len(midi_notes) < 2:
            return [0]
        intervals = [0]
        for i in range(1, len(midi_notes)):
            interval = midi_notes[i] - midi_notes[i-1]
            if abs(interval) <= self.tolerance:
                interval = 0
            intervals.append(interval)
        return intervals

class RhythmQuantizer:
    def __init__(self):
        self.standard_durations = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0]
    
    def quantize(self, durations):
        quantized = []
        for d in durations:
            closest = min(self.standard_durations, key=lambda x: abs(x - d))
            quantized.append(closest)
        return quantized
    
    def classify(self, durations):
        if not durations:
            return []
        median_duration = np.median(durations)
        rhythm_codes = []
        for d in durations:
            ratio = d / median_duration if median_duration > 0 else 1
            if ratio < 0.6:
                rhythm_codes.append('S')
            elif ratio > 1.5:
                rhythm_codes.append('L')
            else:
                rhythm_codes.append('M')
        return rhythm_codes

class MelodyComparator:
    def compare_with_dtw(self, intervals1, intervals2):
        if not intervals1 or not intervals2:
            return {'similarity': 0, 'method': 'dtw', 'error': 'No data'}
        
        seq1 = np.array(intervals1).reshape(-1, 1)
        seq2 = np.array(intervals2).reshape(-1, 1)
        
        try:
            distance, path = fastdtw(seq1, seq2, dist=euclidean)
            max_distance = len(intervals1) + len(intervals2)
            normalized_distance = distance / max_distance if max_distance > 0 else 1
            similarity = max(0, (1 - normalized_distance) * 100)
            
            verdict = "⚠️ ALTA COINCIDENCIA" if similarity >= 85 else \
                      "⚡ COINCIDENCIA MEDIA" if similarity >= 60 else \
                      "✅ SIN COINCIDENCIA"
            
            return {
                'similarity': round(similarity, 2),
                'distance': round(distance, 2),
                'method': 'dtw',
                'verdict': verdict,
                'alignment_path': path[:10] if len(path) > 10 else path,
                'notes_compared': min(len(intervals1), len(intervals2))
            }
        except Exception as e:
            return self.compare_simple(intervals1, intervals2)
    
    def compare_simple(self, intervals1, intervals2):
        min_len = min(len(intervals1), len(intervals2))
        if min_len == 0:
            return {'similarity': 0, 'method': 'simple'}
        matches = sum(1 for i in range(min_len) if intervals1[i] == intervals2[i])
        similarity = (matches / min_len) * 100
        verdict = "⚠️ ALTA" if similarity >= 85 else "⚡ MEDIA" if similarity >= 60 else "✅ BAJA"
        return {'similarity': round(similarity, 2), 'method': 'simple', 'verdict': verdict}

class ContourGenerator:
    def generate(self, midi_notes, num_points=50):
        if not midi_notes or len(midi_notes) < 2:
            return {'normalized': [], 'original': []}
        
        original = [int(n) for n in midi_notes]
        min_pitch = min(original)
        max_pitch = max(original)
        pitch_range = max_pitch - min_pitch if max_pitch > min_pitch else 1
        
        normalized = [int(((n - min_pitch) / pitch_range) * 100) for n in original]
        
        if len(normalized) < num_points:
            x_original = np.linspace(0, 1, len(normalized))
            x_target = np.linspace(0, 1, num_points)
            f = interp1d(x_original, normalized, kind='linear')
            interpolated = f(x_target).astype(int).tolist()
        else:
            interpolated = normalized[:num_points]
        
        return {
            'normalized': interpolated,
            'original': original,
            'min_pitch': min_pitch,
            'max_pitch': max_pitch,
            'range': pitch_range
        }

class HashGenerator:
    def generate_audio_hash(self, filepath):
        sha256_hash = hashlib.sha256()
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    
    def generate_melody_hash(self, pattern, timestamp, audio_hash):
        combined = f"{pattern}|{timestamp}|{audio_hash}"
        return hashlib.sha256(combined.encode()).hexdigest()
    
    def generate_json_hash(self, data_dict):
        json_str = json.dumps(data_dict, sort_keys=True)
        return hashlib.sha256(json_str.encode()).hexdigest()

class MelodicCodeGenerator:
    def __init__(self):
        self.note_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
        self.smoother = PitchSmoother()
        self.interval_calc = IntervalCalculator()
        self.rhythm_quant = RhythmQuantizer()
        self.contour_gen = ContourGenerator()
        self.hash_gen = HashGenerator()
    
    def midi_to_note_name(self, midi_note):
        octave = (midi_note // 12) - 1
        note = self.note_names[midi_note % 12]
        return f"{note}{octave}"
    
    def frequency_to_midi(self, frequency):
        if frequency <= 0:
            return 0
        midi = 69 + 12 * np.log2(frequency / 440.0)
        return midi
    
    def generate_code(self, midi_notes, durations, filepath=None):
        midi_notes = self.smoother.quantize(midi_notes)
        midi_notes = self.smoother.smooth(midi_notes)
        midi_notes = self.smoother.remove_outliers(midi_notes)
        
        durations = self.rhythm_quant.quantize(durations)
        intervals = self.interval_calc.calculate(midi_notes)
        rhythm = self.rhythm_quant.classify(durations)
        note_names = [self.midi_to_note_name(int(n)) for n in midi_notes]
        contour = self.contour_gen.generate(midi_notes)
        
        interval_str = ','.join(map(str, intervals))
        rhythm_str = ','.join(rhythm) if rhythm else 'N/A'
        pattern = f"{interval_str}|{rhythm_str}"
        
        timestamp = datetime.now(timezone.utc).isoformat()
        audio_hash = self.hash_gen.generate_audio_hash(filepath) if filepath else 'no_audio'
        melodic_hash = self.hash_gen.generate_melody_hash(pattern, timestamp, audio_hash)
        
        return {
            'midi_notes': [int(n) for n in midi_notes],
            'note_names': note_names,
            'intervals': intervals,
            'interval_code': interval_str,
            'rhythm_code': rhythm_str,
            'durations': durations,
            'contour': contour,
            'melodic_hash': melodic_hash,
            'audio_hash': audio_hash,
            'pattern': pattern,
            'note_count': len(midi_notes),
            'total_duration': sum(durations),
            'timestamp': timestamp,
            'spec_version': MELODIC_CODE_SPEC['version']
        }

class AudioProcessor:
    def __init__(self, sample_rate=22050):
        self.sr = sample_rate
        self.generator = MelodicCodeGenerator()
    
    def extract_pitch(self, y, sr):
        f0, voiced_flag, voiced_probs = librosa.pyin(
            y, 
            fmin=librosa.note_to_hz('C2'),
            fmax=librosa.note_to_hz('C7'),
            sr=sr,
            frame_length=2048,
            hop_length=256
        )
        
        times = librosa.times_like(f0, sr=sr, hop_length=256)
        valid_mask = ~np.isnan(f0) & voiced_flag
        
        frequencies = f0[valid_mask]
        times = times[valid_mask]
        
        return frequencies.tolist(), times.tolist()
    
    def simplify_notes(self, midi_notes, times, min_duration=0.15):
        if not midi_notes:
            return [], []
        
        simplified_notes = [midi_notes[0]]
        simplified_times = [times[0] if times else 0]
        
        for i in range(1, len(midi_notes)):
            if midi_notes[i] != midi_notes[i-1]:
                if len(simplified_times) > 0:
                    duration = times[i] - simplified_times[-1]
                    if duration >= min_duration:
                        simplified_notes.append(midi_notes[i])
                        simplified_times.append(times[i])
        
        return simplified_notes, simplified_times
    
    def calculate_durations(self, times):
        if len(times) < 2:
            return [0.5]
        
        durations = []
        for i in range(len(times)):
            if i < len(times) - 1:
                duration = times[i+1] - times[i]
            else:
                duration = 0.5
            durations.append(max(0.1, duration))
        
        return durations
    
    def process_audio(self, filepath):
        y, sr = librosa.load(filepath, sr=self.sr)
        frequencies, times = self.extract_pitch(y, sr)
        
        midi_notes = [self.generator.frequency_to_midi(f) for f in frequencies]
        simplified_notes, simplified_times = self.simplify_notes(midi_notes, times)
        durations = self.calculate_durations(simplified_times)
        
        min_len = min(len(simplified_notes), len(durations))
        simplified_notes = simplified_notes[:min_len]
        durations = durations[:min_len]
        
        return {
            'midi_notes': simplified_notes,
            'durations': durations,
            'audio_duration': len(y)/sr,
            'notes_detected': len(simplified_notes),
            'filepath': filepath
        }

processor = AudioProcessor()
generator = MelodicCodeGenerator()
comparator = MelodyComparator()

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'version': '3.0',
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'spec_version': MELODIC_CODE_SPEC['version'],
        'improvements': ['pitch_smoothing', 'interval_tolerance', 'dtw_comparison',
                        'contour_generation', 'strong_hash', 'pdf_ready_output']
    })

@app.route('/spec', methods=['GET'])
def get_spec():
    return jsonify(MELODIC_CODE_SPEC)

@app.route('/analyze', methods=['POST'])
def analyze():
    if 'audio' not in request.files:
        return jsonify({'error': 'No audio file provided'}), 400
    
    file = request.files['audio']
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(filepath)
    
    try:
        result = processor.process_audio(filepath)
        code = generator.generate_code(result['midi_notes'], result['durations'], filepath)
        
        output = {
            'melody': {
                'midi_notes': code['midi_notes'],
                'note_names': code['note_names'],
                'durations': code['durations'],
                'contour': code['contour']
            },
            'analysis': {
                'intervals': code['intervals'],
                'interval_code': code['interval_code'],
                'rhythm_code': code['rhythm_code'],
                'pattern': code['pattern']
            },
            'metadata': {
                'note_count': code['note_count'],
                'total_duration': code['total_duration'],
                'audio_duration': result['audio_duration'],
                'notes_detected': result['notes_detected'],
                'timestamp': code['timestamp'],
                'spec_version': code['spec_version']
            },
            'verification': {
                'melodic_hash': code['melodic_hash'],
                'audio_hash': code['audio_hash'],
                'filename': file.filename
            }
        }
        
        output['verification']['json_hash'] = generator.hash_gen.generate_json_hash(output)
        
        os.remove(filepath)
        
        return jsonify({
            'success': True,
            **output
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/compare', methods=['POST'])
def compare():
    if 'audio1' not in request.files or 'audio2' not in request.files:
        return jsonify({'error': 'Se requieren 2 archivos de audio'}), 400
    
    file1 = request.files['audio1']
    file2 = request.files['audio2']
    
    filepath1 = os.path.join(app.config['UPLOAD_FOLDER'], file1.filename)
    filepath2 = os.path.join(app.config['UPLOAD_FOLDER'], file2.filename)
    
    file1.save(filepath1)
    file2.save(filepath2)
    
    try:
        result1 = processor.process_audio(filepath1)
        result2 = processor.process_audio(filepath2)
        
        code1 = generator.generate_code(result1['midi_notes'], result1['durations'], filepath1)
        code2 = generator.generate_code(result2['midi_notes'], result2['durations'], filepath2)
        
        comparison = comparator.compare_with_dtw(code1['intervals'], code2['intervals'])
        
        os.remove(filepath1)
        os.remove(filepath2)
        
        return jsonify({
            'success': True,
            'comparison': comparison,
            'melody_a': {
                'intervals': code1['intervals'],
                'pattern': code1['pattern'],
                'hash': code1['melodic_hash']
            },
            'melody_b': {
                'intervals': code2['intervals'],
                'pattern': code2['pattern'],
                'hash': code2['melodic_hash']
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/generate-certificate', methods=['POST'])
def generate_certificate():
    data = request.json
    certificate_data = {
        'type': 'MelodyProof Certificate',
        'version': '1.0',
        'issued_at': datetime.now(timezone.utc).isoformat(),
        'melody': data.get('melody', {}),
        'analysis': data.get('analysis', {}),
        'verification': data.get('verification', {}),
        'legal_notice': 'Este documento constituye evidencia digital de registro melódico'
    }
    
    certificate_hash = generator.hash_gen.generate_json_hash(certificate_data)
    
    return jsonify({
        'success': True,
        'certificate': certificate_data,
        'certificate_hash': certificate_hash
    })

if __name__ == '__main__':
    print("🎵 MelodyProof Backend V3.0 (PRODUCTO) Iniciando...")
    print("📡 API disponible en: http://localhost:5000")
    print("✅ Mejoras aplicadas:")
    print("   1. DTW para comparación robusta")
    print("   2. Especificación formal documentada")
    print("   3. Contorno melódico explícito")
    print("   4. Hash fuerte (audio + patrón + timestamp)")
    print("   5. Output estructurado para PDF")
    print("\n📋 Endpoints:")
    print("   GET  /health - Verificar estado")
    print("   GET  /spec - Obtener especificación formal")
    print("   POST /analyze - Analizar audio")
    print("   POST /compare - Comparar 2 melodías")
    print("   POST /generate-certificate - Generar datos para PDF")
    app.run(debug=True, port=5000)