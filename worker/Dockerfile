FROM nvidia/cuda:12.6.3-devel-ubuntu22.04 AS build
COPY search.cu /src/search.cu
RUN nvcc -O3 -std=c++17 -shared -Xcompiler=-fPIC -gencode arch=compute_80,code=compute_80 /src/search.cu -o /search.so

FROM nvidia/cuda:12.6.3-runtime-ubuntu22.04
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip ca-certificates && rm -rf /var/lib/apt/lists/* && pip3 install --no-cache-dir runpod==1.7.13
WORKDIR /app
COPY --from=build /search.so .
COPY handler.py subsets.py ./
CMD ["python3","-u","handler.py"]
