import pandas as pd
import numpy as np
from sklearn.preprocessing import LabelEncoder, StandardScaler
import re
import uuid
import json
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

class DatasetPreprocessor:
    """
    FIXED preprocessor with proper option parsing
    """
    
    def __init__(self, reference_scaler=None, reference_tag_encoder=None):
        self.scaler = reference_scaler or StandardScaler()
        self.tag_encoder = reference_tag_encoder or LabelEncoder()
        self.preprocessing_stats = {}
        
    def load_dataset(self, filepath, block_name):
        """Load dataset with error handling"""
        try:
            df = pd.read_csv(filepath, encoding='utf-8')
            print(f"✓ Loaded {block_name}: {len(df)} questions")
            print(f"  Columns: {list(df.columns)}")
            return df
        except UnicodeDecodeError:
            df = pd.read_csv(filepath, encoding='latin-1')
            print(f"✓ Loaded {block_name}: {len(df)} questions (latin-1 encoding)")
            print(f"  Columns: {list(df.columns)}")
            return df
        except Exception as e:
            print(f"✗ Error loading {block_name}: {str(e)}")
            return None
    
    def inspect_first_rows(self, df, block_name):
        """Inspect first few rows to understand structure"""
        print(f"\n🔍 Inspecting {block_name} structure:")
        print(f"\nFirst row sample:")
        for col in df.columns:
            value = df[col].iloc[0] if len(df) > 0 else 'N/A'
            print(f"  {col}: {str(value)[:100]}")
    
    def standardize_columns(self, df, block_name):
        """Standardize column names across different datasets"""
        rename_dict = {
            'Question Text': 'question_text',
            'Difficulty Level': 'difficulty',
            'Correct Answer': 'answer',
            'Chapter / Subtopic': 'tag',
            'ID': 'id'
        }
        
        # Apply renames only for columns that exist
        existing_renames = {k: v for k, v in rename_dict.items() if k in df.columns}
        df = df.rename(columns=existing_renames)
        
        # Generate ID if not exists
        if 'id' not in df.columns:
            df['id'] = [f"{block_name}_{i:04d}" for i in range(len(df))]
        
        # Set tag if not exists
        if 'tag' not in df.columns:
            if 'Chapter / Subtopic' in df.columns:
                df['tag'] = df['Chapter / Subtopic']
            else:
                df['tag'] = block_name
        
        return df
    
    def parse_options_block7(self, df):
        """Parse options for Block 7 (VARC) with separate columns"""
        print("\n  📋 Parsing Block 7 options (separate columns)...")
        
        option_cols = ['Option A', 'Option B', 'Option C', 'Option D']
        
        for i, col in enumerate(option_cols):
            target_col = f'option_{chr(97+i)}'  # option_a, option_b, etc.
            if col in df.columns:
                df[target_col] = df[col].fillna('').astype(str).str.strip()
                # Show sample
                sample = df[target_col].iloc[0] if len(df) > 0 else 'N/A'
                print(f"    {target_col}: {sample[:50]}...")
            else:
                print(f"    ⚠ {col} not found, creating empty column")
                df[target_col] = ''
        
        # Handle Option E if exists (but we'll ignore it for consistency)
        if 'Option E' in df.columns:
            print("    ℹ Note: Option E found but will be ignored for 4-option format")
        
        return df
    
    def parse_options_standard(self, df):
        """IMPROVED: Parse options for standard format"""
        print("\n  📋 Parsing standard format options...")
        
        # Check what column contains the options
        possible_cols = ['Options / Answer Choices', 'Options', 'Answer Choices']
        options_col = None
        
        for col in possible_cols:
            if col in df.columns:
                options_col = col
                print(f"    Found options in: '{col}'")
                break
        
        if options_col is None:
            print("    ⚠ No options column found, checking for individual option columns...")
            # Check if options are already in separate columns
            if all(col in df.columns for col in ['Option A', 'Option B', 'Option C', 'Option D']):
                return self.parse_options_block7(df)
            else:
                print("    ⚠ Creating empty option columns")
                for opt in ['option_a', 'option_b', 'option_c', 'option_d']:
                    df[opt] = ''
                return df
        
        # Show sample of options format
        sample = df[options_col].iloc[0] if len(df) > 0 else 'N/A'
        print(f"    Sample format: {str(sample)[:100]}...")
        
        def split_options(options_str):
            """IMPROVED option splitting logic"""
            if pd.isna(options_str) or options_str == '':
                return ['', '', '', '']
            
            options_str = str(options_str).strip()
            
            # Method 1: Check for labeled options (a), b), c), d) OR a., b., c., d.
            pattern1 = re.findall(r'[a-d][\)\.]\s*([^a-d\)\.]+?)(?=[a-d][\)\.]|$)', options_str, re.IGNORECASE)
            if len(pattern1) >= 4:
                opts = [opt.strip() for opt in pattern1[:4]]
                return opts
            
            # Method 2: Check for newline or semicolon separated
            if '\n' in options_str:
                opts = [opt.strip() for opt in options_str.split('\n') if opt.strip()]
                if len(opts) >= 4:
                    return opts[:4]
            
            if ';' in options_str:
                opts = [opt.strip() for opt in options_str.split(';') if opt.strip()]
                if len(opts) >= 4:
                    return opts[:4]
            
            # Method 3: Comma-separated (but respect parentheses)
            # Split by comma, but not inside parentheses
            opts = []
            current = ''
            paren_depth = 0
            
            for char in options_str:
                if char == '(':
                    paren_depth += 1
                    current += char
                elif char == ')':
                    paren_depth -= 1
                    current += char
                elif char == ',' and paren_depth == 0:
                    if current.strip():
                        opts.append(current.strip())
                    current = ''
                else:
                    current += char
            
            # Add the last option
            if current.strip():
                opts.append(current.strip())
            
            # Clean up option labels if they exist
            cleaned_opts = []
            for opt in opts:
                # Remove leading a), b), c), d) or a., b., c., d.
                opt_clean = re.sub(r'^[a-d][\)\.]\s*', '', opt, flags=re.IGNORECASE).strip()
                cleaned_opts.append(opt_clean)
            
            # Ensure exactly 4 options
            cleaned_opts = (cleaned_opts + ['', '', '', ''])[:4]
            
            return cleaned_opts
        
        # Apply option parsing
        print("    Splitting options...")
        options_df = df[options_col].apply(split_options).apply(pd.Series)
        options_df.columns = ['option_a', 'option_b', 'option_c', 'option_d']
        
        # Show samples
        print("    Sample parsed options:")
        for i, col in enumerate(['option_a', 'option_b', 'option_c', 'option_d']):
            sample = options_df[col].iloc[0] if len(options_df) > 0 else 'N/A'
            print(f"      {col}: {sample[:50]}...")
        
        # Drop the original options column and add parsed columns
        df = pd.concat([df.drop(options_col, axis=1), options_df], axis=1)
        
        return df
    
    def encode_difficulty(self, df, block_name):
        """Encode difficulty levels with comprehensive mapping"""
        difficulty_mapping = {
            'Very Easy': 0, 'very easy': 0, 'VERY EASY': 0,
            'Easy': 1, 'easy': 1, 'EASY': 1,
            'Moderate': 2, 'moderate': 2, 'MODERATE': 2, 'Medium': 2, 'medium': 2,
            'Difficult': 3, 'difficult': 3, 'DIFFICULT': 3,
            'Hard': 3, 'hard': 3, 'HARD': 3, 'Very Hard': 3, 'very hard': 3
        }
        
        df['difficulty_numeric'] = df['difficulty'].map(difficulty_mapping)
        
        # Handle unmapped values
        unmapped = df[df['difficulty_numeric'].isnull()]['difficulty'].unique()
        if len(unmapped) > 0:
            print(f"  ⚠ Unmapped difficulty values in {block_name}: {unmapped}")
            df['difficulty_numeric'] = df['difficulty_numeric'].fillna(2)  # Default to Moderate
        
        return df
    
    def encode_answer(self, df, block_name):
        """Encode answer choices"""
        # Normalize answers to lowercase and strip whitespace
        df['answer_normalized'] = df['answer'].astype(str).str.strip().str.lower()
        
        answer_mapping = {'a': 0, 'b': 1, 'c': 2, 'd': 3}
        df['answer_numeric'] = df['answer_normalized'].map(answer_mapping)
        
        # Handle unmapped values
        unmapped = df[df['answer_numeric'].isnull()]['answer'].unique()
        if len(unmapped) > 0:
            print(f"  ⚠ Unmapped answer values in {block_name}: {unmapped}")
            df['answer_numeric'] = df['answer_numeric'].fillna(0)  # Default to 'a'
        
        return df
    
    def parse_option_to_numeric(self, option):
        """
        Advanced option parser with better handling of text, numbers, and special formats
        """
        if pd.isna(option) or option == '':
            return 0.0
        
        option_str = str(option).strip()
        
        # Handle empty or very short strings
        if len(option_str) == 0:
            return 0.0
        
        # Remove common prefixes/suffixes
        clean_option = option_str
        for pattern in ['Rs.', 'Rs', '$', '₹', '%', '?', '!', 'INR']:
            clean_option = clean_option.replace(pattern, '').strip()
        
        # Try direct numeric conversion
        try:
            return float(clean_option)
        except ValueError:
            pass
        
        # Try extracting first number (handles cases like "20 years", "150 km")
        numbers = re.findall(r'-?\d+\.?\d*', clean_option)
        if numbers:
            try:
                return float(numbers[0])
            except ValueError:
                pass
        
        # For pure text, use length-based heuristic (more stable than hash)
        text_value = len(option_str) * 100 + sum(ord(c) for c in option_str[:5])
        return float(text_value % 10000)
    
    def engineer_features(self, df):
        """Create all engineered features"""
        
        # 1. Text-based features
        df['question_length'] = df['question_text'].fillna('').astype(str).str.len()
        df['question_word_count'] = df['question_text'].fillna('').astype(str).str.split().str.len()
        
        # 2. Parse options to numeric
        for opt in ['option_a', 'option_b', 'option_c', 'option_d']:
            df[f'{opt}_numeric'] = df[opt].apply(self.parse_option_to_numeric)
        
        # 3. Option statistics
        option_cols = ['option_a_numeric', 'option_b_numeric', 'option_c_numeric', 'option_d_numeric']
        df['options_mean'] = df[option_cols].mean(axis=1)
        df['options_std'] = df[option_cols].std(axis=1)
        df['options_range'] = df[option_cols].max(axis=1) - df[option_cols].min(axis=1)
        
        # Replace inf and -inf with 0
        df[['options_std', 'options_range']] = df[['options_std', 'options_range']].replace([np.inf, -np.inf], 0)
        
        # 4. Correct option value
        df['correct_option_value'] = df.apply(
            lambda row: row[f'option_{row["answer_normalized"]}_numeric'] 
            if row['answer_normalized'] in ['a', 'b', 'c', 'd'] else 0, 
            axis=1
        )
        
        # 5. Answer position
        df['answer_position'] = df['answer_numeric']
        
        # 6. Difficulty rarity (will be recomputed globally later)
        df['difficulty_rarity'] = 0.25  # Placeholder
        
        # 7. Difficulty binning
        df['difficulty_bin'] = pd.cut(
            df['difficulty_numeric'], 
            bins=[-0.5, 0.5, 1.5, 2.5, 3.5],
            labels=['very_easy', 'easy', 'moderate', 'difficult']
        )
        
        return df
    
    def preprocess_dataset(self, df, block_name, is_block7=False):
        """Main preprocessing pipeline"""
        print(f"\n{'='*60}")
        print(f"Processing {block_name}")
        print(f"{'='*60}")
        
        # Inspect structure
        self.inspect_first_rows(df, block_name)
        
        # Step 1: Standardize columns
        df = self.standardize_columns(df, block_name)
        
        # Step 2: Parse options
        if is_block7:
            df = self.parse_options_block7(df)
        else:
            df = self.parse_options_standard(df)
        
        # Step 3: Encode difficulty
        df = self.encode_difficulty(df, block_name)
        
        # Step 4: Encode answer
        df = self.encode_answer(df, block_name)
        
        # Step 5: Engineer features
        df = self.engineer_features(df)
        
        # Step 6: Quality checks
        self.print_quality_checks(df, block_name)
        
        return df
    
    def print_quality_checks(self, df, block_name):
        """Print quality check statistics"""
        print(f"\n📊 Quality Checks for {block_name}:")
        print(f"  Total questions: {len(df)}")
        
        # Check for empty options
        empty_options = 0
        for opt in ['option_a', 'option_b', 'option_c', 'option_d']:
            empty = (df[opt].fillna('').astype(str).str.strip() == '').sum()
            if empty > 0:
                print(f"  ⚠ Empty {opt}: {empty} questions")
                empty_options += empty
        
        if empty_options > 0:
            print(f"  ⚠ Total questions with empty options: {empty_options}")
        
        print(f"\n  Difficulty distribution:")
        for level, count in df['difficulty_numeric'].value_counts().sort_index().items():
            level_name = ['Very Easy', 'Easy', 'Moderate', 'Difficult'][int(level)]
            print(f"    {level_name}: {count} ({count/len(df)*100:.1f}%)")
        
        print(f"\n  Answer distribution:")
        for ans, count in df['answer_numeric'].value_counts().sort_index().items():
            ans_letter = ['A', 'B', 'C', 'D'][int(ans)]
            print(f"    {ans_letter}: {count} ({count/len(df)*100:.1f}%)")
        
        duplicates = df.duplicated(subset=['question_text'], keep=False).sum()
        print(f"\n  Duplicate questions: {duplicates}")
        
        missing = df[['question_text']].isnull().sum().sum()
        print(f"  Missing question text: {missing}")
    
    def merge_and_finalize(self, dfs, block_names, output_file='processed_combined_datasets.csv'):
        """Merge datasets and apply global transformations"""
        print(f"\n{'='*60}")
        print("Merging and Finalizing Datasets")
        print(f"{'='*60}")
        
        # Combine all dataframes
        combined_df = pd.concat(dfs, ignore_index=True)
        print(f"\n✓ Combined {len(combined_df)} questions from {len(dfs)} datasets")
        
        # CRITICAL: Filter out questions with empty options BEFORE finalizing
        print("\n🧹 Filtering questions with empty options...")
        initial_count = len(combined_df)
        
        for opt in ['option_a', 'option_b', 'option_c', 'option_d']:
            combined_df = combined_df[combined_df[opt].fillna('').astype(str).str.strip() != '']
        
        filtered_count = initial_count - len(combined_df)
        if filtered_count > 0:
            print(f"  ⚠ Removed {filtered_count} questions with empty options")
        
        # Ensure unique IDs
        combined_df['id'] = [f"Q{i:06d}" for i in range(len(combined_df))]
        
        # Global tag encoding
        combined_df['tag_encoded'] = self.tag_encoder.fit_transform(combined_df['tag'].fillna('Unknown'))
        print(f"\n📑 Tag categories ({len(self.tag_encoder.classes_)}): {list(self.tag_encoder.classes_)[:10]}...")
        
        # Global difficulty rarity
        difficulty_counts = combined_df['difficulty_numeric'].value_counts()
        combined_df['difficulty_rarity'] = combined_df['difficulty_numeric'].map(
            lambda x: 1.0 / difficulty_counts.get(x, 1)
        )
        
        # Normalize numeric features globally
        numeric_features = ['question_length', 'question_word_count', 'options_mean', 
                           'options_std', 'options_range']
        
        # Replace any remaining inf/-inf
        for col in numeric_features:
            combined_df[col] = combined_df[col].replace([np.inf, -np.inf], 0)
        
        combined_df[numeric_features] = self.scaler.fit_transform(combined_df[numeric_features])
        
        # Handle NaN values
        numeric_cols = combined_df.select_dtypes(include=[np.number]).columns
        combined_df[numeric_cols] = combined_df[numeric_cols].fillna(0)
        
        # Handle categorical NaN
        if 'difficulty_bin' in combined_df.columns:
            if not isinstance(combined_df['difficulty_bin'].dtype, pd.CategoricalDtype):
                combined_df['difficulty_bin'] = pd.Categorical(combined_df['difficulty_bin'])
            combined_df['difficulty_bin'] = combined_df['difficulty_bin'].cat.add_categories(['unknown'])
            combined_df['difficulty_bin'] = combined_df['difficulty_bin'].fillna('unknown')
        
        string_cols = combined_df.select_dtypes(include=['object']).columns
        combined_df[string_cols] = combined_df[string_cols].fillna('')
        
        # Select final columns in correct order
        final_columns = [
            'id', 'question_text', 'option_a', 'option_b', 'option_c', 'option_d',
            'answer', 'difficulty', 'difficulty_numeric', 'answer_numeric', 'tag_encoded',
            'option_a_numeric', 'option_b_numeric', 'option_c_numeric', 'option_d_numeric',
            'correct_option_value', 'question_length', 'question_word_count',
            'options_mean', 'options_std', 'options_range', 'answer_position',
            'difficulty_rarity', 'difficulty_bin'
        ]
        
        combined_df = combined_df[final_columns]
        
        # Save processed data
        combined_df.to_csv(output_file, index=False)
        print(f"\n💾 Saved: {output_file}")
        
        # Save a sample for inspection
        sample_file = output_file.replace('.csv', '_sample.csv')
        combined_df.head(20).to_csv(sample_file, index=False)
        print(f"💾 Saved sample: {sample_file}")
        
        # Save metadata
        metadata = {
            'total_questions': len(combined_df),
            'datasets': block_names,
            'difficulty_distribution': {int(k): int(v) for k, v in combined_df['difficulty_numeric'].value_counts().to_dict().items()},
            'answer_distribution': {int(k): int(v) for k, v in combined_df['answer_numeric'].value_counts().to_dict().items()},
            'tag_categories': self.tag_encoder.classes_.tolist(),
            'feature_columns': final_columns,
            'numeric_features_scaled': numeric_features,
            'preprocessing_date': pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        metadata_file = output_file.replace('.csv', '_metadata.json')
        with open(metadata_file, 'w') as f:
            json.dump(metadata, f, indent=2)
        print(f"💾 Saved: {metadata_file}")
        
        # Print final statistics
        print(f"\n{'='*60}")
        print("✨ Final Dataset Statistics")
        print(f"{'='*60}")
        print(f"Total Questions: {len(combined_df)}")
        print(f"Features: {len(final_columns)}")
        print(f"Datasets: {', '.join(block_names)}")
        print(f"\nDifficulty Distribution:")
        for level, count in combined_df['difficulty_numeric'].value_counts().sort_index().items():
            level_name = ['Very Easy', 'Easy', 'Moderate', 'Difficult'][int(level)]
            print(f"  {level_name}: {count} ({count/len(combined_df)*100:.1f}%)")
        
        print(f"\n💡 TIP: Check '{sample_file}' to verify the data looks correct!")
        
        return combined_df


def main():
    """Main execution function"""
    print("="*60)
    print("FIXED Dataset Preprocessing Pipeline")
    print("="*60)
    
    # Initialize preprocessor
    preprocessor = DatasetPreprocessor()
    
    # Define datasets
    datasets = [
        ('Block 1 Arithmetic.csv', 'Block_1_Arithmetic', False),
        ('BLOCK_2_NumberSystem_Arranged.csv', 'Block_2_NumberSystem', False),
        ('BLOCK - 7 VARC.csv', 'Block_7_VARC', True)
    ]
    
    # Process each dataset
    processed_dfs = []
    block_names = []
    
    for filepath, block_name, is_block7 in datasets:
        if not Path(filepath).exists():
            print(f"\n⚠ Warning: {filepath} not found, skipping...")
            continue
        
        df = preprocessor.load_dataset(filepath, block_name)
        if df is not None:
            processed_df = preprocessor.preprocess_dataset(df, block_name, is_block7)
            processed_dfs.append(processed_df)
            block_names.append(block_name)
    
    if not processed_dfs:
        print("\n✗ Error: No datasets were successfully processed!")
        return
    
    # Merge and save
    combined_df = preprocessor.merge_and_finalize(
        processed_dfs, 
        block_names,
        'processed_combined_datasets.csv'
    )
    
    print("\n" + "="*60)
    print("✅ PREPROCESSING COMPLETE!")
    print("="*60)
    print("\n📋 Next Steps:")
    print("  1. Open 'processed_combined_datasets_sample.csv' to verify data")
    print("  2. Check that questions and options look correct")
    print("  3. If options still look wrong, share a sample row from your original CSV")
    print("  4. Once verified, run the ML training script")


if __name__ == "__main__":
    main()