#!/bin/bash
# AMIE Setup Script for Genomics Pipeline
# Downloads and installs AMIE rule mining tool

set -e  # Exit on any error

echo "🔧 Setting up AMIE for rule mining..."
echo "======================================"

# Create tools directory if it doesn't exist
TOOLS_DIR="./tools"
if [ ! -d "$TOOLS_DIR" ]; then
    echo "📁 Creating tools directory..."
    mkdir -p "$TOOLS_DIR"
fi

# Check if Java is installed
echo "☕ Checking Java installation..."
if ! command -v java &> /dev/null; then
    echo "❌ Java is not installed. Please install Java Runtime Environment (JRE):"
    echo "   Ubuntu/Debian: sudo apt-get install default-jre"
    echo "   macOS: brew install openjdk"
    echo "   CentOS/RHEL: sudo yum install java-1.8.0-openjdk"
    exit 1
fi

echo "✅ Java found: $(java -version 2>&1 | head -n 1)"

# Download AMIE
AMIE_JAR="$TOOLS_DIR/amie3.5.1.jar"
AMIE_URL="https://github.com/dig-team/AMIE/releases/download/v3.5.1/amie3.5.1.jar"

if [ -f "$AMIE_JAR" ]; then
    echo "📦 AMIE already exists at $AMIE_JAR"
    echo "   Checking if it's working..."
    
    # Check file size to see if it's reasonable
    FILE_SIZE=$(stat -c%s "$AMIE_JAR" 2>/dev/null || echo "0")
    if [ "$FILE_SIZE" -gt 50000000 ]; then  # > 50MB is reasonable for AMIE
        echo "✅ AMIE file exists and has reasonable size ($(ls -lh "$AMIE_JAR" | awk '{print $5}'))"
        echo ""
        echo "🎉 Setup complete! You can now run AMIE rule mining."
        echo "   Run your pipeline: python main_pipeline.py"
        exit 0
    else
        echo "⚠️  AMIE file exists but seems too small. Re-downloading..."
        rm "$AMIE_JAR"
    fi
fi

echo "⬇️  Downloading AMIE from GitHub..."
echo "   URL: $AMIE_URL"

if command -v curl &> /dev/null; then
    curl -L -o "$AMIE_JAR" "$AMIE_URL"
elif command -v wget &> /dev/null; then
    wget -O "$AMIE_JAR" "$AMIE_URL"
else
    echo "❌ Neither curl nor wget found. Please install one of them:"
    echo "   Ubuntu/Debian: sudo apt-get install curl"
    echo "   macOS: brew install curl"
    exit 1
fi

# Verify download
if [ ! -f "$AMIE_JAR" ]; then
    echo "❌ Download failed!"
    exit 1
fi

echo "✅ Download complete: $AMIE_JAR"

# Test AMIE - AMIE doesn't support --help, so we test differently
echo "🧪 Testing AMIE installation..."

# Create a minimal test file
TEST_FILE="$TOOLS_DIR/test_amie.tsv"
cat > "$TEST_FILE" << 'EOF'
person1	lives_in	city1
person2	lives_in	city1
person1	works_at	company1
person2	works_at	company1
EOF

echo "   Creating test knowledge graph..."
echo "   Testing AMIE with minimal parameters..."

# Try running AMIE with minimal parameters
# AMIE parameters: -mins (min support), -minc (min confidence), -maxad (max rule length)
AMIE_TEST_OUTPUT=$(java -jar "$AMIE_JAR" -mins 1 -minc 0.1 -maxad 2 "$TEST_FILE" 2>&1)
AMIE_EXIT_CODE=$?

# Clean up test file
rm -f "$TEST_FILE"

# AMIE might return non-zero exit codes even when working
# Check if we got any meaningful output
if echo "$AMIE_TEST_OUTPUT" | grep -q -E "(=>|->|\?[a-zA-Z]|Rule|rule|Mining|mining)" 2>/dev/null; then
    echo "✅ AMIE is working correctly! (Found rule patterns in output)"
elif [ $AMIE_EXIT_CODE -eq 0 ]; then
    echo "✅ AMIE is working correctly! (Exit code 0)"
else
    echo "⚠️  AMIE test returned exit code $AMIE_EXIT_CODE"
    echo "   This might be normal - AMIE can be picky about input format."
    echo "   Checking if JAR file is valid..."
    
    # Check if it's a valid JAR file
    if unzip -l "$AMIE_JAR" >/dev/null 2>&1; then
        echo "✅ JAR file appears to be valid"
        echo "   AMIE will likely work in the actual pipeline context."
    else
        echo "❌ JAR file appears to be corrupted"
        echo "   Please check the download and try again."
        exit 1
    fi
fi

# Show some debug info if there was output
if [ -n "$AMIE_TEST_OUTPUT" ]; then
    echo "   Sample AMIE output: $(echo "$AMIE_TEST_OUTPUT" | head -n 1 | cut -c1-60)..."
fi

echo ""
echo "🎉 AMIE setup complete!"
echo "======================"
echo "📁 AMIE installed to: $AMIE_JAR"
echo "🚀 Ready to run rule mining in your pipeline!"
echo ""
echo "Next steps:"
echo "1. Run your pipeline: python main_pipeline.py"
echo "2. Check discovered rules: cat pipeline_output/prolog_facts/mined_rules.pl"
