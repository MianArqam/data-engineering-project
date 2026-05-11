@echo off
REM Run Spark Structured Streaming using local java & spark dependencies (using 8.3 paths to avoid spaces in paths)
cd /d "%~dp0"

echo [run-streaming] Setting up environment variables...
set "JAVA_HOME=C:\Users\muham\OneDrive\Desktop\DATAEN~1\.local_deps\java"
set "SPARK_HOME=C:\Users\muham\OneDrive\Desktop\DATAEN~1\.local_deps\spark"
set "HADOOP_HOME=C:\Users\muham\OneDrive\Desktop\DATAEN~1\.local_deps\hadoop"
set "PATH=%SPARK_HOME%\bin;%JAVA_HOME%\bin;%HADOOP_HOME%\bin;%PATH%"
set "PYSPARK_PYTHON=C:\Users\muham\OneDrive\Desktop\DATAEN~1\.venv\Scripts\python.exe"
set "PYSPARK_DRIVER_PYTHON=C:\Users\muham\OneDrive\Desktop\DATAEN~1\.venv\Scripts\python.exe"

echo [run-streaming] Running spark-submit...
spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.4 jobs\streaming\spark_stream_consumer.py
